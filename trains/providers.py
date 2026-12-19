"""
Seat-data providers.

A provider turns some source of seat data (a CSV file, an authorised live API)
into SeatRecord objects. apply_records() then checks them and writes them to
the database. The rest of the site never cares where the data came from.
"""
import csv
import io
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from django.db import transaction
from django.utils import timezone

from .models import Journey, Reservation, Seat, SeatOccupancy, Train

REQUIRED_COLUMNS = ["train_no", "journey_date", "coach", "seat", "from_station", "to_station"]


@dataclass
class SeatRecord:
    train_number: str
    journey_date: date          # the date the train leaves its FIRST station
    coach: str
    seat: int
    bookings: list = field(default_factory=list)   # [(from_code, to_code)]; empty = vacant all the way
    line: int = 0               # first CSV line of this seat, for error messages


@dataclass
class ImportReport:
    seats: int = 0
    bookings: int = 0
    skipped: list = field(default_factory=list)

    def summary(self):
        return (f"{self.seats} seats imported ({self.bookings} bookings), "
                f"{len(self.skipped)} problems")


class SeatDataProvider:
    """Every provider has a name, and a fetch() that returns (records, errors)."""
    name = "provider"

    def fetch(self):
        raise NotImplementedError


class CsvProvider(SeatDataProvider):
    """
    One row per booking:
        train_no,journey_date,coach,seat,from_station,to_station
    A seat with no bookings gets ONE row with empty from_station and to_station,
    meaning "we know this seat is vacant for the whole journey".
    """
    name = "CSV file"

    def __init__(self, text):
        self.text = text

    def fetch(self):
        reader = csv.DictReader(io.StringIO(self.text))
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("Missing columns: " + ", ".join(missing))

        records, errors, bad_keys = {}, [], set()
        for number, row in enumerate(reader, start=2):      # line 1 is the header
            try:
                key = (row["train_no"].strip(), date.fromisoformat(row["journey_date"].strip()),
                       row["coach"].strip(), int(row["seat"]))
            except (ValueError, AttributeError):
                errors.append(f"line {number}: bad train_no, journey_date (YYYY-MM-DD) or seat")
                continue

            start = (row["from_station"] or "").strip().upper()
            end = (row["to_station"] or "").strip().upper()
            if bool(start) != bool(end):
                bad_keys.add(key)
                errors.append(f"line {number}: from_station and to_station must both be filled or both empty")
                continue

            record = records.setdefault(key, SeatRecord(*key, line=number))
            if start:
                record.bookings.append((start, end))

        return [r for k, r in records.items() if k not in bad_keys], errors


class NotConfigured(Exception):
    pass


class LiveProvider(SeatDataProvider):
    """
    Where an AUTHORISED live data provider plugs in.

    Only use an official or licensed API, follow its terms, and never scrape
    protected railway sites or bypass CAPTCHAs. fetch() must call that API and
    return (list of SeatRecord, list of error strings). Its data must be stored
    with a DataSource whose kind is LIVE, so the site can show LIVE or OUTDATED.
    """
    name = "Live provider"

    def fetch(self):
        raise NotConfigured("No authorised live data provider is configured yet.")


def find_overlap(intervals):
    ordered = sorted(intervals)
    return any(a[1] > b[0] for a, b in zip(ordered, ordered[1:]))


@transaction.atomic
def apply_records(records, source, now=None):
    """Checks each seat, then replaces its stored bookings. A seat is imported
    only if ALL its bookings are valid, so a half-valid seat never looks vacant."""
    now = now or timezone.now()
    report = ImportReport()
    stops_by_train = {}

    for record in records:
        label = f"line {record.line}: seat {record.coach}-{record.seat}"
        train = Train.objects.filter(number=record.train_number).first()
        if train is None:
            report.skipped.append(f"{label}: train {record.train_number} not found")
            continue

        if train.pk not in stops_by_train:
            stops_by_train[train.pk] = {s.station.code: s for s in
                                        train.stops.select_related("station")}
        stops = stops_by_train[train.pk]

        seat = Seat.objects.filter(coach__train=train, coach__number=record.coach,
                                   number=record.seat).first()
        if seat is None:
            report.skipped.append(f"{label} is not set up (add it in Admin > Seats)")
            continue

        problem, resolved = None, []
        for start_code, end_code in record.bookings:
            start, end = stops.get(start_code), stops.get(end_code)
            if start is None or end is None:
                problem = f"station {start_code if start is None else end_code} is not on this train's route"
            elif start.order >= end.order:
                problem = f"{start_code} to {end_code} runs against the route"
            else:
                resolved.append((start, end))
            if problem:
                break
        if not problem and find_overlap([(a.order, b.order) for a, b in resolved]):
            problem = "bookings overlap"
        if problem:
            report.skipped.append(f"{label}: {problem}")
            continue

        journey, _ = Journey.objects.get_or_create(train=train, date=record.journey_date)
        Reservation.objects.filter(journey=journey, seat=seat).delete()
        Reservation.objects.bulk_create(
            [Reservation(journey=journey, seat=seat, from_stop=a, to_stop=b)
             for a, b in resolved])
        SeatOccupancy.objects.update_or_create(
            journey=journey, seat=seat, defaults={"source": source, "updated_at": now})

        report.seats += 1
        report.bookings += len(resolved)

    return report


def import_csv_text(text, source):
    """Used by both the admin page and the command line."""
    records, errors = CsvProvider(text).fetch()
    report = apply_records(records, source)
    report.skipped = errors + report.skipped
    return report
