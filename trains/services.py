from dataclasses import dataclass, field
from datetime import timedelta

from django.utils import timezone

from .models import Journey, Reservation, Seat, SeatOccupancy

# LIVE data older than this is shown as OUTDATED
MAX_LIVE_AGE = timedelta(hours=6)


@dataclass
class SeatResult:
    status: str  # vacant, partial, occupied, unknown
    vacant: list = field(default_factory=list)    # [(from_order, to_order), ...]
    occupied: list = field(default_factory=list)


def merge_legs(legs):
    """[0, 1, 3] becomes [(0, 2), (3, 4)]"""
    ranges = []
    for leg in legs:
        if ranges and ranges[-1][1] == leg:
            ranges[-1] = (ranges[-1][0], leg + 1)
        else:
            ranges.append((leg, leg + 1))
    return ranges


def valid_reservation(item):
    try:
        start, end = item
        return int(start) == start and int(end) == end and start < end
    except (TypeError, ValueError):
        return False


def check_seat(reservations, start, end):
    """
    reservations: list of (boarding_order, leaving_order), or None if no data
    start, end: orders of the passenger's journey
    """
    if start >= end:
        raise ValueError("Journey start must come before journey end.")

    if reservations is None or not all(valid_reservation(r) for r in reservations):
        return SeatResult("unknown")

    vacant_legs, occupied_legs = [], []
    for leg in range(start, end):
        taken = any(board <= leg < leave for board, leave in reservations)
        (occupied_legs if taken else vacant_legs).append(leg)

    if not occupied_legs:
        status = "vacant"
    elif not vacant_legs:
        status = "occupied"
    else:
        status = "partial"

    return SeatResult(status, merge_legs(vacant_legs), merge_legs(occupied_legs))


def ranges_text(ranges, codes):
    return ", ".join(f"{codes[a]} to {codes[b]}" for a, b in ranges)


def build_report(train, travel_date, from_code, to_code, travel_class, now=None):
    """Seat-by-seat report for one train. Returns None if the stations are wrong."""
    now = now or timezone.now()
    stops = {stop.station.code: stop for stop in train.stops.select_related("station")}
    start, end = stops.get(from_code), stops.get(to_code)
    if start is None or end is None or start.order >= end.order:
        return None

    codes = {stop.order: stop.station.code for stop in stops.values()}
    # A journey is stored under the date the train leaves its FIRST station
    journey_date = travel_date - timedelta(days=start.day - 1)
    journey = Journey.objects.filter(train=train, date=journey_date).first()

    seats = (Seat.objects
             .filter(coach__train=train, coach__travel_class=travel_class)
             .select_related("coach").order_by("coach__number", "number"))

    occupancy, bookings = {}, {}
    if journey:
        occupancy = {o.seat_id: o for o in
                     SeatOccupancy.objects.filter(journey=journey).select_related("source")}
        for item in (Reservation.objects.filter(journey=journey)
                     .select_related("from_stop", "to_stop")):
            bookings.setdefault(item.seat_id, []).append(
                (item.from_stop.order, item.to_stop.order))

    rows, kinds, outdated = [], set(), False
    for seat in seats:
        record = occupancy.get(seat.id)
        note = ""
        if record is None:
            result, note = SeatResult("unknown"), "No data"
        elif record.source.kind == "LIVE" and now - record.updated_at > MAX_LIVE_AGE:
            result, note, outdated = SeatResult("unknown"), "Outdated", True
        else:
            result = check_seat(bookings.get(seat.id, []), start.order, end.order)
            kinds.add(record.source.kind)

        rows.append({
            "coach": seat.coach.number,
            "seat": seat.number,
            "berth": seat.get_berth_display(),
            "berth_code": seat.berth,
            "status": result.status,
            "vacant": ranges_text(result.vacant, codes),
            "occupied": ranges_text(result.occupied, codes),
            "note": note,
        })

    if outdated:
        label = "OUTDATED"
    elif not kinds:
        label = "NO DATA"
    elif kinds == {"LIVE"}:
        label = "LIVE"
    else:
        label = "SAMPLE"

    counts = {name: 0 for name in ("vacant", "partial", "occupied", "unknown")}
    for row in rows:
        counts[row["status"]] += 1

    berths = sorted({(row["berth_code"], row["berth"]) for row in rows})

    return {"start": start, "end": end, "journey_date": journey_date,
            "label": label, "rows": rows, "counts": counts, "berths": berths}
