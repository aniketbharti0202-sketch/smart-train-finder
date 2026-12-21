"""Tests that the data rules hold: wrong or clashing data must never get in."""
import tempfile
from datetime import date, time
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, RestrictedError
from django.test import TestCase

from trains.models import (Coach, DataSource, FavouriteTrain, Journey, Reservation,
                           SavedSearch, Seat, SeatOccupancy, Station, Train, TrainStop)
from trains.providers import SeatDataProvider


def make_train(number, codes=("GWL", "VGLJ", "BINA", "BPL")):
    train = Train.objects.create(number=number, name=f"Train {number}")
    stops = []
    for order, code in enumerate(codes):
        station, _ = Station.objects.get_or_create(code=code, defaults={"name": code})
        stops.append(TrainStop.objects.create(
            train=train, station=station, order=order, arrival=time(8 + order, 0),
            departure=time(8 + order, 0)))
    coach = Coach.objects.create(train=train, number="S1", travel_class="SL")
    seat = Seat.objects.create(coach=coach, number=1, berth="LB")
    journey = Journey.objects.create(train=train, date=date(2026, 12, 25))
    return train, stops, seat, journey


class ReservationRuleTests(TestCase):
    def setUp(self):
        self.train, self.stops, self.seat, self.journey = make_train("00001")

    def booking(self, start, end, **kw):
        return Reservation(journey=kw.get("journey", self.journey), seat=kw.get("seat", self.seat),
                           from_stop=self.stops[start], to_stop=self.stops[end])

    def test_a_valid_booking_passes(self):
        self.booking(0, 2).full_clean()

    def test_an_incomplete_booking_is_left_to_the_form_to_complain_about(self):
        self.assertIsNone(Reservation().clean())

    def test_boarding_must_come_before_destination(self):
        for start, end in ((2, 1), (1, 1)):
            with self.assertRaisesMessage(ValidationError, "must come before"):
                self.booking(start, end).full_clean()

    def test_overlapping_bookings_are_refused(self):
        self.booking(0, 2).save()
        for start, end in ((1, 3), (0, 1), (0, 3), (1, 2)):
            with self.assertRaisesMessage(ValidationError, "already reserved"):
                self.booking(start, end).full_clean()

    def test_touching_bookings_are_fine(self):
        self.booking(0, 2).save()
        self.booking(2, 3).full_clean()     # starts exactly where the first one ends

    def test_a_booking_does_not_clash_with_itself_when_edited(self):
        saved = self.booking(0, 2)
        saved.save()
        saved.full_clean()

    def test_another_seat_or_journey_is_independent(self):
        self.booking(0, 3).save()
        other_seat = Seat.objects.create(coach=self.seat.coach, number=2, berth="UB")
        self.booking(0, 3, seat=other_seat).full_clean()
        other_day = Journey.objects.create(train=self.train, date=date(2026, 12, 26))
        self.booking(0, 3, journey=other_day).full_clean()

    def test_seat_and_stops_must_belong_to_the_journeys_train(self):
        _, other_stops, other_seat, _ = make_train("00002")
        with self.assertRaisesMessage(ValidationError, "must belong"):
            self.booking(0, 2, seat=other_seat).full_clean()
        wrong = Reservation(journey=self.journey, seat=self.seat,
                            from_stop=other_stops[0], to_stop=other_stops[2])
        with self.assertRaisesMessage(ValidationError, "must belong"):
            wrong.full_clean()


class DatabaseRuleTests(TestCase):
    """The database itself refuses duplicates, even if the Python checks are skipped."""

    def setUp(self):
        self.train, self.stops, self.seat, self.journey = make_train("00001")
        self.source = DataSource.objects.create(name="Demo", kind="SAMPLE")
        self.user = User.objects.create_user("asha", password="x")

    def refuses(self, make):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make()

    def test_duplicates_are_refused(self):
        station = Station.objects.get(code="GWL")
        self.refuses(lambda: Station.objects.create(code="GWL", name="again"))
        self.refuses(lambda: Train.objects.create(number="00001", name="again"))
        self.refuses(lambda: TrainStop.objects.create(train=self.train, station=station, order=9))
        self.refuses(lambda: TrainStop.objects.create(
            train=self.train, station=Station.objects.create(code="NEW", name="n"), order=0))
        self.refuses(lambda: Coach.objects.create(train=self.train, number="S1", travel_class="SL"))
        self.refuses(lambda: Seat.objects.create(coach=self.seat.coach, number=1, berth="LB"))
        self.refuses(lambda: Journey.objects.create(train=self.train, date=self.journey.date))

    def test_per_user_duplicates_are_refused(self):
        SeatOccupancy.objects.create(journey=self.journey, seat=self.seat, source=self.source,
                                     updated_at="2026-12-20T10:00:00+05:30")
        self.refuses(lambda: SeatOccupancy.objects.create(
            journey=self.journey, seat=self.seat, source=self.source,
            updated_at="2026-12-20T11:00:00+05:30"))
        gwl, bpl = Station.objects.get(code="GWL"), Station.objects.get(code="BPL")
        SavedSearch.objects.create(user=self.user, source=gwl, destination=bpl, travel_class="SL")
        self.refuses(lambda: SavedSearch.objects.create(
            user=self.user, source=gwl, destination=bpl, travel_class="SL"))
        FavouriteTrain.objects.create(user=self.user, train=self.train)
        self.refuses(lambda: FavouriteTrain.objects.create(user=self.user, train=self.train))

    def test_a_station_in_use_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            Station.objects.get(code="GWL").delete()

    def test_a_stop_with_bookings_cannot_be_deleted_on_its_own(self):
        Reservation.objects.create(journey=self.journey, seat=self.seat,
                                   from_stop=self.stops[0], to_stop=self.stops[1])
        with self.assertRaises(RestrictedError):
            self.stops[0].delete()
        self.assertEqual(Reservation.objects.count(), 1)

    def test_a_datasource_in_use_cannot_be_deleted(self):
        SeatOccupancy.objects.create(journey=self.journey, seat=self.seat, source=self.source,
                                     updated_at="2026-12-20T10:00:00+05:30")
        with self.assertRaises(ProtectedError):
            self.source.delete()

    def test_deleting_a_train_removes_everything_that_belongs_to_it(self):
        Reservation.objects.create(journey=self.journey, seat=self.seat,
                                   from_stop=self.stops[0], to_stop=self.stops[1])
        self.train.delete()
        for model in (TrainStop, Coach, Seat, Journey, Reservation):
            self.assertEqual(model.objects.count(), 0, model.__name__)

    def test_every_model_has_a_readable_name(self):
        reservation = Reservation.objects.create(journey=self.journey, seat=self.seat,
                                                 from_stop=self.stops[0], to_stop=self.stops[1])
        occupancy = SeatOccupancy.objects.create(
            journey=self.journey, seat=self.seat, source=self.source,
            updated_at="2026-12-20T10:00:00+05:30")
        saved = SavedSearch.objects.create(user=self.user, source=Station.objects.get(code="GWL"),
                                           destination=Station.objects.get(code="BPL"))
        favourite = FavouriteTrain.objects.create(user=self.user, train=self.train)
        for obj in (Station.objects.get(code="GWL"), self.train, self.stops[0], self.seat.coach,
                    self.seat, self.journey, self.source, occupancy, reservation, saved, favourite):
            self.assertTrue(str(obj).strip(), type(obj).__name__)
            self.assertNotIn("object (", str(obj), type(obj).__name__)


class SmallGapTests(TestCase):
    def test_logged_in_users_are_sent_away_from_the_register_page(self):
        self.client.force_login(User.objects.create_user("asha", password="x"))
        self.assertRedirects(self.client.get("/register/"), "/dashboard/")

    def test_staff_without_permission_cannot_open_the_import_page(self):
        staff = User.objects.create_user("clerk", password="x", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/admin/trains/datasource/import-vacancy/").status_code, 403)

    def test_the_base_provider_must_be_extended(self):
        with self.assertRaises(NotImplementedError):
            SeatDataProvider().fetch()

    def test_import_vacancy_reports_a_missing_file_and_bad_columns(self):
        DataSource.objects.create(name="Demo", kind="SAMPLE")
        with self.assertRaisesMessage(CommandError, "No such file"):
            call_command("import_vacancy", "no-such-file.csv", "--source", "Demo")
        bad = Path(tempfile.mkdtemp()) / "bad.csv"
        bad.write_text("a,b\n1,2\n")
        with self.assertRaisesMessage(CommandError, "Missing columns"):
            call_command("import_vacancy", str(bad), "--source", "Demo")

    def test_demo_bookings_need_a_route_with_two_stops(self):
        make_train("00009", codes=("GWL",))
        with self.assertRaisesMessage(CommandError, "fewer than 2 stops"):
            call_command("seed_demo_bookings", "00009", stdout=StringIO())

    def test_login_counter_survives_a_cache_hiccup(self):
        cache.clear()
        User.objects.create_user("asha", password="Str0ng-pass-99")
        with mock.patch.object(cache, "incr", side_effect=ValueError):
            response = self.client.post("/login/", {"username": "asha", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
