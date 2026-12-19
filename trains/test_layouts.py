from collections import Counter
from datetime import time
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from trains.layouts import berths_for
from trains.models import (Coach, DataSource, Journey, Reservation, Seat,
                           SeatOccupancy, Station, Train, TrainStop)
from trains.services import build_report


def run(*args):
    out = StringIO()
    call_command(*args, stdout=out)
    return out.getvalue()


class LayoutTests(TestCase):
    def test_sleeper_has_72_berths_in_bays_of_eight(self):
        berths = berths_for("SL")
        self.assertEqual(len(berths), 72)
        self.assertEqual(berths[:8], ["LB", "MB", "UB", "LB", "MB", "UB", "SL", "SU"])
        self.assertEqual(Counter(berths), {"LB": 18, "MB": 18, "UB": 18, "SL": 9, "SU": 9})

    def test_3ac_matches_sleeper(self):
        self.assertEqual(berths_for("3A"), berths_for("SL"))

    def test_2ac_has_54_berths(self):
        berths = berths_for("2A")
        self.assertEqual(len(berths), 54)
        self.assertEqual(berths[:6], ["LB", "UB", "LB", "UB", "SL", "SU"])
        self.assertNotIn("MB", berths)

    def test_1ac_has_24_berths(self):
        self.assertEqual(len(berths_for("1A")), 24)


class TrainSetup(TestCase):
    def setUp(self):
        self.train = Train.objects.create(number="01028", name="Test")
        for order, code in enumerate(["GKP", "PRYJ", "BINA", "DR"]):
            station = Station.objects.create(code=code, name=code)
            TrainStop.objects.create(train=self.train, station=station, order=order, day=1,
                                     arrival=time(8 + order, 0), departure=time(8 + order, 0))


class GenerateCoachesTests(TrainSetup):
    def test_creates_coaches_and_seats(self):
        output = run("generate_coaches", "01028", "--sleeper", "S1", "S2", "--ac2", "A1")
        self.assertEqual(Coach.objects.count(), 3)
        self.assertEqual(Seat.objects.count(), 72 + 72 + 54)
        self.assertIn("3 coaches and 198 seats", output)
        self.assertEqual(Coach.objects.get(number="A1").travel_class, "2A")

    def test_seat_berths_follow_the_layout(self):
        run("generate_coaches", "01028", "--sleeper", "S1")
        seat = Seat.objects.get(coach__number="S1", number=7)
        self.assertEqual(seat.berth, "SL")

    def test_running_twice_creates_nothing_new(self):
        run("generate_coaches", "01028", "--ac3", "B1")
        output = run("generate_coaches", "01028", "--ac3", "B1")
        self.assertIn("0 coaches and 0 seats", output)
        self.assertEqual(Seat.objects.count(), 72)

    def test_missing_seats_are_filled_in_without_touching_others(self):
        run("generate_coaches", "01028", "--ac3", "B1")
        Seat.objects.filter(number__gt=70).delete()
        output = run("generate_coaches", "01028", "--ac3", "B1")
        self.assertIn("2 seats", output)

    def test_errors(self):
        for args in (["99999", "--sleeper", "S1"],
                     ["01028"],
                     ["01028", "--sleeper", "S1", "--ac3", "S1"],
                     ["01028", "--sleeper", "TOOLONG"]):
            with self.assertRaises(CommandError):
                call_command("generate_coaches", *args)

    def test_cannot_change_the_class_of_an_existing_coach(self):
        run("generate_coaches", "01028", "--sleeper", "S1")
        with self.assertRaises(CommandError):
            call_command("generate_coaches", "01028", "--ac3", "S1")
        self.assertEqual(Coach.objects.get(number="S1").travel_class, "SL")

    def test_one_bad_coach_creates_nothing(self):
        run("generate_coaches", "01028", "--sleeper", "S1")
        with self.assertRaises(CommandError):
            call_command("generate_coaches", "01028", "--sleeper", "S2", "--ac3", "S1")
        self.assertFalse(Coach.objects.filter(number="S2").exists())


class DemoBookingTests(TrainSetup):
    def setUp(self):
        super().setUp()
        run("generate_coaches", "01028", "--sleeper", "S1")

    def snapshot(self):
        return sorted(Reservation.objects.values_list(
            "journey__date", "seat__number", "from_stop__order", "to_stop__order"))

    def test_fills_every_day_with_sample_data(self):
        output = run("seed_demo_bookings", "01028", "--days", "3", "--unknown", "0")
        self.assertEqual(Journey.objects.count(), 3)
        self.assertEqual(SeatOccupancy.objects.count(), 3 * 72)
        self.assertEqual(set(DataSource.objects.values_list("kind", flat=True)), {"SAMPLE"})
        self.assertIn("SAMPLE data for 01028", output)

    def test_some_seats_are_left_unknown(self):
        run("seed_demo_bookings", "01028", "--days", "1", "--unknown", "0.5")
        count = SeatOccupancy.objects.count()
        self.assertTrue(10 < count < 62, count)

    def test_same_seed_gives_same_data_and_another_seed_differs(self):
        run("seed_demo_bookings", "01028", "--days", "2", "--seed", "5")
        first = self.snapshot()
        run("seed_demo_bookings", "01028", "--days", "2", "--seed", "5")
        self.assertEqual(self.snapshot(), first)
        run("seed_demo_bookings", "01028", "--days", "2", "--seed", "6")
        self.assertNotEqual(self.snapshot(), first)

    def test_no_booking_ever_overlaps_another(self):
        run("seed_demo_bookings", "01028", "--days", "5", "--fill", "0.9")
        for booking in Reservation.objects.all():
            booking.full_clean()

    def test_fill_zero_means_everything_vacant(self):
        run("seed_demo_bookings", "01028", "--days", "1", "--fill", "0", "--unknown", "0")
        self.assertFalse(Reservation.objects.exists())
        report = build_report(self.train, timezone.localdate(), "GKP", "DR", "SL")
        self.assertEqual(report["counts"]["vacant"], 72)
        self.assertEqual(report["label"], "SAMPLE")

    def test_fill_one_means_everything_occupied(self):
        run("seed_demo_bookings", "01028", "--days", "1", "--fill", "1", "--unknown", "0")
        report = build_report(self.train, timezone.localdate(), "GKP", "DR", "SL")
        self.assertEqual(report["counts"]["occupied"], 72)

    def test_errors(self):
        for args in (["99999"], ["01028", "--days", "0"], ["01028", "--fill", "2"],
                     ["01028", "--unknown", "-1"]):
            with self.assertRaises(CommandError):
                call_command("seed_demo_bookings", *args)

    def test_train_without_seats(self):
        Seat.objects.all().delete()
        with self.assertRaisesMessage(CommandError, "generate_coaches"):
            call_command("seed_demo_bookings", "01028")
