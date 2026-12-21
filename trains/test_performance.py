"""
Speed guards. They count database queries, because the number of queries must stay
the same whether the site holds 6 seats or 6,000. (Timing tests would fail on a
slow laptop, so we count queries instead.)
"""
import re
from datetime import time, timedelta
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from trains.models import (FavouriteTrain, SavedSearch, Station, Train, TrainStop)


def run(*args):
    call_command(*args, stdout=StringIO())


def make_train(number, codes=("GKP", "PRYJ", "BINA", "DR")):
    train = Train.objects.create(number=number, name=f"Train {number}",
                                 timetable_date=timezone.localdate())
    for order, code in enumerate(codes):
        station, _ = Station.objects.get_or_create(code=code, defaults={"name": code})
        TrainStop.objects.create(train=train, station=station, order=order, day=1,
                                 arrival=time(8 + order, 0), departure=time(8 + order, 0))
    return train


def queries_for(client, url, **extra):
    client.get(url, **extra)                      # first visit warms caches
    with CaptureQueriesContext(connection) as captured:
        response = client.get(url, **extra)
    assert response.status_code == 200, (url, response.status_code)
    return len(captured)


class PageQueryTests(TestCase):
    def setUp(self):
        self.day = timezone.localdate()
        self.seats_url = f"/train/10001/?source=GKP&destination=DR&date={self.day}&class=SL"
        self.search_url = f"/?source=GKP&destination=DR&date={self.day}&class=SL"

    def test_seat_page_query_count_does_not_grow_with_the_number_of_seats(self):
        make_train("10001")
        run("generate_coaches", "10001", "--sleeper", "S1")
        run("seed_demo_bookings", "10001", "--days", "1")
        small = queries_for(self.client, self.seats_url)

        run("generate_coaches", "10001", "--sleeper", "S2", "S3", "S4", "S5", "S6")
        run("seed_demo_bookings", "10001", "--days", "1")
        large = queries_for(self.client, self.seats_url)

        self.assertEqual(small, large)
        self.assertLessEqual(large, 8)

    def test_search_query_count_does_not_grow_with_the_number_of_trains(self):
        make_train("10001")
        one = queries_for(self.client, self.search_url)
        for number in range(10002, 10008):
            make_train(str(number))
        many = queries_for(self.client, self.search_url)
        self.assertEqual(one, many)
        self.assertLessEqual(many, 8)

    def test_dashboard_query_count_does_not_grow_with_saved_items(self):
        user = User.objects.create_user("asha", password="x")
        self.client.force_login(user)
        make_train("10001")
        gkp, dr = Station.objects.get(code="GKP"), Station.objects.get(code="DR")
        SavedSearch.objects.create(user=user, source=gkp, destination=dr)
        FavouriteTrain.objects.create(user=user, train=Train.objects.get(number="10001"))
        few = queries_for(self.client, "/dashboard/")

        for index in range(15):
            station = Station.objects.create(code=f"T{index}", name="t")
            SavedSearch.objects.create(user=user, source=station, destination=dr)
            FavouriteTrain.objects.create(user=user, train=make_train(f"2{index:04d}"))
        many = queries_for(self.client, "/dashboard/")
        self.assertEqual(few, many)

    def test_book_page_is_cheap(self):
        make_train("10001")
        url = f"/book/?train=10001&source=GKP&destination=DR&date={self.day}&class=SL"
        self.assertLessEqual(queries_for(self.client, url), 8)


class AdminQueryTests(TestCase):
    """Admin pages must stay fast when the tables are big."""

    LISTS = ["station", "train", "trainstop", "coach", "seat", "journey",
             "seatoccupancy", "reservation", "datasource", "savedsearch", "favouritetrain"]

    def setUp(self):
        self.client.force_login(User.objects.create_superuser("boss", password="x"))
        make_train("10001")
        run("generate_coaches", "10001", "--sleeper", "S1")
        run("seed_demo_bookings", "10001", "--days", "1", "--fill", "1", "--unknown", "0")

    def counts(self):
        return {name: queries_for(self.client, f"/admin/trains/{name}/") for name in self.LISTS}

    def test_list_pages_do_not_grow_with_the_number_of_rows(self):
        small = self.counts()
        run("generate_coaches", "10001", "--sleeper", "S2", "S3", "S4")
        run("seed_demo_bookings", "10001", "--days", "3", "--fill", "1", "--unknown", "0")
        large = self.counts()
        for name in self.LISTS:
            self.assertEqual(small[name], large[name], name)
            self.assertLessEqual(large[name], 8, name)

    def test_add_page_has_no_giant_dropdowns(self):
        run("generate_coaches", "10001", "--sleeper", "S2", "S3", "S4")
        run("seed_demo_bookings", "10001", "--days", "2", "--fill", "1", "--unknown", "0")
        for name in ("reservation", "seatoccupancy"):
            self.assertLessEqual(queries_for(self.client, f"/admin/trains/{name}/add/"), 8, name)


class CompressionTests(TestCase):
    URL = "/login/"

    def test_pages_are_compressed_when_the_browser_accepts_it(self):
        plain = self.client.get(self.URL)
        zipped = self.client.get(self.URL, HTTP_ACCEPT_ENCODING="gzip")
        self.assertNotIn("Content-Encoding", plain.headers)
        self.assertEqual(zipped.headers["Content-Encoding"], "gzip")
        self.assertLess(len(zipped.content), len(plain.content))

    def test_csrf_token_is_different_in_every_response(self):
        """This is what keeps compression from leaking the token (BREACH)."""
        pattern = re.compile(r'name="csrfmiddlewaretoken" value="([^"]+)"')
        first = pattern.search(self.client.get(self.URL).content.decode()).group(1)
        second = pattern.search(self.client.get(self.URL).content.decode()).group(1)
        self.assertNotEqual(first, second)
