import csv
import json
import tempfile
from datetime import date, timedelta
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from trains.models import (Coach, DataSource, Journey, Reservation, Seat, Station,
                           Train, TrainStop)

HEADER = ["date", "train_no", "train_name", "train_type", "seq", "station_code",
          "halts_here", "sch_arrival", "sch_arrival_date", "sch_departure"]


def write_csv(path, rows):
    with open(path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(HEADER)
        writer.writerows(rows)


def run(command, *args):
    out = StringIO()
    call_command(command, *args, stdout=out)
    return out.getvalue()


GOOD_RUN = [
    ["2026-08-20", "12345", "TEST EXP", "EXP", 1, "AAA", 1, "22:00:00", "20 Aug 2026", "22:00:00"],
    ["2026-08-20", "12345", "TEST EXP", "EXP", 2, "PASS", 0, "23:00:00", "20 Aug 2026", "23:00:00"],
    ["2026-08-20", "12345", "TEST EXP", "EXP", 3, "BBB", 1, "01:00:00", "21 Aug 2026", "01:05:00"],
    ["2026-08-20", "12345", "TEST EXP", "EXP", 4, "CCC", 1, "05:00:00", "21 Aug 2026", "05:00:00"],
]
OLDER_RUN = [
    ["2026-08-01", "12345", "TEST EXP", "EXP", 1, "ZZZ", 1, "10:00:00", "01 Aug 2026", "10:00:00"],
    ["2026-08-01", "12345", "TEST EXP", "EXP", 2, "AAA", 1, "12:00:00", "01 Aug 2026", "12:00:00"],
]


class ImportTrainTests(TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def file(self, name, rows):
        path = self.dir / name
        write_csv(path, rows)
        return str(path)

    def test_imports_latest_run_and_halts_only(self):
        path = self.file("a.csv", OLDER_RUN + GOOD_RUN)
        run("import_train", path)
        train = Train.objects.get(number="12345")
        self.assertEqual(train.timetable_date, date(2026, 8, 20))
        codes = list(train.stops.values_list("station__code", flat=True))
        self.assertEqual(codes, ["AAA", "BBB", "CCC"])      # no PASS, no ZZZ

    def test_times_and_day_numbers(self):
        run("import_train", self.file("a.csv", GOOD_RUN))
        stops = list(TrainStop.objects.order_by("order"))
        self.assertEqual([s.day for s in stops], [1, 2, 2])
        self.assertIsNone(stops[0].arrival)
        self.assertIsNone(stops[-1].departure)
        self.assertEqual(stops[1].departure.strftime("%H:%M"), "01:05")

    def test_importing_twice_creates_no_duplicates(self):
        path = self.file("a.csv", GOOD_RUN)
        run("import_train", path)
        run("import_train", path)
        self.assertEqual(Train.objects.count(), 1)
        self.assertEqual(TrainStop.objects.count(), 3)

    def test_since_skips_old_trains(self):
        path = self.file("a.csv", GOOD_RUN)
        output = run("import_train", path, "--since", "2026-09-01")
        self.assertEqual(Train.objects.count(), 0)
        self.assertIn("1 old", output)

    def test_route_that_visits_a_station_twice_is_skipped(self):
        loop = GOOD_RUN + [["2026-08-20", "12345", "TEST EXP", "EXP", 5, "AAA", 1,
                            "08:00:00", "21 Aug 2026", "08:00:00"]]
        output = run("import_train", self.file("a.csv", loop))
        self.assertEqual(Train.objects.count(), 0)
        self.assertIn("1 unclear route", output)

    def test_empty_file(self):
        output = run("import_train", self.file("a.csv", []))
        self.assertIn("1 empty", output)

    def test_pattern_imports_many_files(self):
        self.file("one.csv", GOOD_RUN)
        second = [[r[0], "54321"] + r[2:] for r in GOOD_RUN]
        self.file("two.csv", second)
        output = run("import_train", str(self.dir / "*.csv"))
        self.assertEqual(Train.objects.count(), 2)
        self.assertIn("2 imported", output)

    def test_a_broken_file_does_not_stop_the_others(self):
        bad = self.dir / "bad.csv"
        bad.write_text("date,train_no\n2026-08-20,1\n")
        good = self.file("good.csv", GOOD_RUN)
        output = run("import_train", str(bad), good)
        self.assertIn("1 imported", output)
        self.assertIn("1 unreadable", output)
        self.assertEqual(Train.objects.count(), 1)


class ReimportWithBookingsTests(TestCase):
    """Importing a train again must never destroy or crash on its bookings."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "a.csv"
        write_csv(self.path, GOOD_RUN)
        run("import_train", str(self.path))
        self.train = Train.objects.get(number="12345")
        coach = Coach.objects.create(train=self.train, number="S1", travel_class="SL")
        seat = Seat.objects.create(coach=coach, number=1, berth="LB")
        journey = Journey.objects.create(train=self.train, date=date(2026, 8, 20))
        stops = list(self.train.stops.order_by("order"))
        Reservation.objects.create(journey=journey, seat=seat,
                                   from_stop=stops[0], to_stop=stops[2])

    def test_same_route_refreshes_times_and_keeps_bookings(self):
        changed = [r[:9] + ["09:45:00"] if r[5] == "AAA" else r for r in GOOD_RUN]
        write_csv(self.path, changed)
        output = run("import_train", str(self.path))
        self.assertIn("1 imported", output)
        first = self.train.stops.order_by("order").first()
        self.assertEqual(first.departure.strftime("%H:%M"), "09:45")
        self.assertEqual(Reservation.objects.count(), 1)

    def test_same_route_keeps_the_same_stop_rows(self):
        before = list(self.train.stops.order_by("order").values_list("pk", flat=True))
        run("import_train", str(self.path))
        self.assertEqual(list(self.train.stops.order_by("order").values_list("pk", flat=True)), before)

    def test_changed_route_with_bookings_is_locked_and_nothing_changes(self):
        other = [r[:5] + ["NEW" if r[5] == "BBB" else r[5]] + r[6:] for r in GOOD_RUN]
        other = [r[:2] + ["RENAMED"] + r[3:] for r in other]
        write_csv(self.path, other)
        output = run("import_train", str(self.path))
        self.assertIn("1 locked", output)
        self.assertIn("has bookings", output)
        self.train.refresh_from_db()
        self.assertEqual(self.train.name, "TEST EXP")
        self.assertEqual(list(self.train.stops.order_by("order").values_list("station__code", flat=True)),
                         ["AAA", "BBB", "CCC"])
        self.assertEqual(Reservation.objects.count(), 1)

    def test_changed_route_without_bookings_is_replaced(self):
        Reservation.objects.all().delete()
        other = [r[:5] + ["NEW" if r[5] == "BBB" else r[5]] + r[6:] for r in GOOD_RUN]
        write_csv(self.path, other)
        output = run("import_train", str(self.path))
        self.assertIn("1 imported", output)
        self.assertEqual(list(self.train.stops.order_by("order").values_list("station__code", flat=True)),
                         ["AAA", "NEW", "CCC"])


class ImportStationsTests(TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        features = [
            {"properties": {"code": "AAA", "name": "ALPHA JN"}},
            {"properties": {"code": "BBB", "name": "BETA"}},
            {"properties": {"code": "NEW", "name": "NOT IN OUR DATABASE"}},
            {"properties": {"code": "XX-1", "name": "XX-1"}},
            {"properties": {"code": "DDD", "name": "DDD"}},
        ]
        self.json = self.dir / "stations.json"
        self.json.write_text(json.dumps({"features": features}))
        self.manual = self.dir / "manual.csv"
        self.manual.write_text("code,name\nCCC,Charlie Nagar\n")
        for code, name in [("AAA", "AAA"), ("BBB", "My Own Name"),
                           ("CCC", "CCC"), ("DDD", "DDD")]:
            Station.objects.create(code=code, name=name)

    def run_it(self):
        return run("import_stations", str(self.json), "--manual", str(self.manual))

    def test_fills_in_names_from_the_file(self):
        self.run_it()
        self.assertEqual(Station.objects.get(code="AAA").name, "Alpha Jn")

    def test_never_overwrites_a_name_you_set(self):
        self.run_it()
        self.assertEqual(Station.objects.get(code="BBB").name, "My Own Name")

    def test_never_creates_stations(self):
        self.run_it()
        self.assertFalse(Station.objects.filter(code__in=["NEW", "XX-1"]).exists())
        self.assertEqual(Station.objects.count(), 4)

    def test_manual_file_covers_newer_stations(self):
        self.run_it()
        self.assertEqual(Station.objects.get(code="CCC").name, "Charlie Nagar")

    def test_reports_stations_still_named_by_code(self):
        output = self.run_it()
        self.assertIn("1 still show only the code: DDD", output)


class OutdatedTimetableTests(TestCase):
    def make(self, stamped):
        train = Train.objects.create(number="99999", name="Old Express", timetable_date=stamped)
        for order, (code, at) in enumerate([("GWL", "08:00"), ("BPL", "13:00")]):
            station, _ = Station.objects.get_or_create(code=code, defaults={"name": code})
            TrainStop.objects.create(
                train=train, station=station, order=order, day=1,
                arrival=at if order else None, departure=None if order else at)

    def page(self):
        return self.client.get("/?source=GWL&destination=BPL&date=2026-12-25")

    def test_old_timetable_is_marked_outdated(self):
        self.make(timezone.localdate() - timedelta(days=200))
        self.assertContains(self.page(), "OUTDATED")

    def test_recent_timetable_is_not(self):
        self.make(timezone.localdate() - timedelta(days=10))
        self.assertNotContains(self.page(), "OUTDATED")
