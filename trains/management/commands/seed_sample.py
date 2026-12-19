from datetime import time

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from trains.models import (Coach, DataSource, Journey, Reservation, Seat,
                           SeatOccupancy, Station, Train, TrainStop)


class Command(BaseCommand):
    help = "Adds SAMPLE data"

    @transaction.atomic
    def handle(self, *args, **options):
        train, _ = Train.objects.get_or_create(
            number="00001", defaults={"name": "Sample Express"})

        stops = {}
        route = [("GWL", "Gwalior", time(8, 0)),
                 ("VGLJ", "Virangana Lakshmibai Jhansi", time(9, 30)),
                 ("BINA", "Bina", time(11, 30)),
                 ("BPL", "Bhopal", time(13, 30))]
        for order, (code, name, at) in enumerate(route):
            station, _ = Station.objects.get_or_create(code=code, defaults={"name": name})
            stops[code], _ = TrainStop.objects.get_or_create(
                train=train, station=station,
                defaults={"order": order, "arrival": at, "departure": at})

        journey, _ = Journey.objects.get_or_create(train=train, date=timezone.localdate())
        source, _ = DataSource.objects.get_or_create(name="Demo data", kind="SAMPLE")

        # coach, seat, berth, reservations (None = no data)
        data = [("S2", 23, "SL", [("GWL", "BINA")]),
                ("S2", 24, "SU", [("GWL", "VGLJ")]),
                ("S3", 41, "LB", []),
                ("S4", 34, "MB", [("GWL", "VGLJ"), ("VGLJ", "BINA")]),
                ("S5", 10, "MB", [("GWL", "BPL")]),
                ("S5", 11, "UB", None)]

        for coach_no, seat_no, berth, bookings in data:
            coach, _ = Coach.objects.get_or_create(
                train=train, number=coach_no, defaults={"travel_class": "SL"})
            seat, _ = Seat.objects.get_or_create(
                coach=coach, number=seat_no, defaults={"berth": berth})
            if bookings is None:
                continue
            SeatOccupancy.objects.get_or_create(
                journey=journey, seat=seat,
                defaults={"source": source, "updated_at": timezone.now()})
            for start, end in bookings:
                fields = dict(journey=journey, seat=seat,
                              from_stop=stops[start], to_stop=stops[end])
                if not Reservation.objects.filter(**fields).exists():
                    booking = Reservation(**fields)
                    booking.full_clean()
                    booking.save()

        self.stdout.write(self.style.SUCCESS("SAMPLE data added"))