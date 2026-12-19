import random
from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from trains.models import DataSource, Seat, Train
from trains.providers import SeatRecord, apply_records


def random_bookings(rng, codes, fill):
    """Cuts the route into random pieces and books each piece with chance `fill`."""
    bookings, position, last = [], 0, len(codes) - 1
    while position < last:
        end = rng.randint(position + 1, last)
        if rng.random() < fill:
            bookings.append((codes[position], codes[end]))
        position = end
    return bookings


class Command(BaseCommand):
    help = "Creates SYNTHETIC bookings for the next few days. Clearly marked SAMPLE data."

    def add_arguments(self, parser):
        parser.add_argument("train", help="Train number, e.g. 01028")
        parser.add_argument("--days", type=int, default=7)
        parser.add_argument("--fill", type=float, default=0.6,
                            help="Chance (0 to 1) that a piece of the route is booked")
        parser.add_argument("--unknown", type=float, default=0.05,
                            help="Share of seats left with no data")
        parser.add_argument("--seed", type=int, default=1, help="Same seed gives the same data")

    def handle(self, *args, **options):
        train = Train.objects.filter(number=options["train"]).first()
        if train is None:
            raise CommandError(f"Train {options['train']} not found")
        if not 1 <= options["days"] <= 60:
            raise CommandError("--days must be between 1 and 60")
        for name in ("fill", "unknown"):
            if not 0 <= options[name] <= 1:
                raise CommandError(f"--{name} must be between 0 and 1")

        codes = list(train.stops.order_by("order").values_list("station__code", flat=True))
        seats = list(Seat.objects.filter(coach__train=train).select_related("coach"))
        if len(codes) < 2:
            raise CommandError("This train has fewer than 2 stops")
        if not seats:
            raise CommandError("This train has no seats. Run generate_coaches first.")

        source, _ = DataSource.objects.get_or_create(name="Demo data", kind="SAMPLE")
        today = timezone.localdate()

        records = []
        for offset in range(options["days"]):
            day = today + timedelta(days=offset)
            for seat in seats:
                rng = random.Random(f"{options['seed']}-{train.number}-{day}-{seat.pk}")
                if rng.random() < options["unknown"]:
                    continue
                records.append(SeatRecord(
                    train.number, day, seat.coach.number, seat.number,
                    random_bookings(rng, codes, options["fill"])))

        report = apply_records(records, source)
        self.stdout.write(self.style.SUCCESS(
            f"SAMPLE data for {train.number}: {report.summary()}"))
