import csv
import glob
from collections import Counter
from datetime import date, datetime

from django.core.management.base import BaseCommand
from django.db import transaction

from trains.models import Reservation, Station, Train, TrainStop


class Command(BaseCommand):
    help = "Imports the latest run of each train from its CSV file"

    def add_arguments(self, parser):
        parser.add_argument("files", nargs="+", help="CSV files, or patterns like data\\*.csv")
        parser.add_argument("--since", help="Skip trains whose latest run is before this date (YYYY-MM-DD)")

    def handle(self, *args, **options):
        since = date.fromisoformat(options["since"]) if options["since"] else None

        paths = []
        for pattern in options["files"]:
            paths += sorted(glob.glob(pattern)) or [pattern]

        counts = Counter()
        for path in paths:
            try:
                result = self.import_file(path, since)
            except (OSError, KeyError, ValueError) as error:
                self.stdout.write(self.style.WARNING(f"{path}: unreadable ({error!r})"))
                result = "unreadable"
            counts[result] += 1

        self.stdout.write(self.style.SUCCESS(
            f"Done: {counts['imported']} imported, {counts['old']} old, "
            f"{counts['unclear']} unclear route, {counts['empty']} empty, "
            f"{counts['unreadable']} unreadable, {counts['locked']} locked"))

    @transaction.atomic
    def import_file(self, path, since):
        with open(path, newline="", encoding="utf-8-sig") as file:
            rows = [row for row in csv.DictReader(file) if row["date"]]
        if not rows:
            self.stdout.write(self.style.WARNING(f"{path}: no data"))
            return "empty"

        latest = max(row["date"] for row in rows)
        run_date = date.fromisoformat(latest)
        if since and run_date < since:
            self.stdout.write(f"{path}: old (last run {run_date}), skipped")
            return "old"

        halts = [row for row in rows
                 if row["date"] == latest and row["halts_here"] == "1"]
        codes = [row["station_code"] for row in halts]
        if len(halts) < 2 or len(codes) != len(set(codes)):
            self.stdout.write(self.style.WARNING(f"{path}: skipped, unclear route"))
            return "unclear"

        number = halts[0]["train_no"]
        new_stops = []
        for order, row in enumerate(halts):
            arrival_date = datetime.strptime(row["sch_arrival_date"], "%d %b %Y").date()
            new_stops.append({
                "code": row["station_code"],
                "arrival": row["sch_arrival"] if order > 0 else None,
                "departure": row["sch_departure"] if order < len(halts) - 1 else None,
                "day": (arrival_date - run_date).days + 1,
            })

        train = Train.objects.filter(number=number).first()
        existing = list(train.stops.select_related("station").order_by("order")) if train else []
        same_route = [s.station.code for s in existing] == codes

        # A train with bookings must keep its stops, because the bookings point at them.
        if train and not same_route and Reservation.objects.filter(from_stop__train=train).exists():
            self.stdout.write(self.style.WARNING(
                f"{path}: skipped, the route of {number} changed but it has bookings. "
                "Delete its bookings in the admin first."))
            return "locked"

        train, _ = Train.objects.update_or_create(
            number=number,
            defaults={"name": halts[0]["train_name"], "timetable_date": run_date},
        )

        if same_route:
            # Same stations in the same order: only refresh the times. Bookings stay.
            for stop, new in zip(existing, new_stops):
                stop.arrival, stop.departure, stop.day = new["arrival"], new["departure"], new["day"]
                stop.save(update_fields=["arrival", "departure", "day"])
        else:
            train.stops.all().delete()
            for order, new in enumerate(new_stops):
                station, _ = Station.objects.get_or_create(
                    code=new["code"], defaults={"name": new["code"]})
                TrainStop.objects.create(
                    train=train, station=station, order=order, arrival=new["arrival"],
                    departure=new["departure"], day=new["day"])

        self.stdout.write(self.style.SUCCESS(
            f"{train.number} {train.name}: {len(halts)} stops, as of {run_date}"))
        return "imported"
