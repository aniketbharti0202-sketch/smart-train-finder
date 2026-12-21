import tempfile
from datetime import date, time, timedelta
from io import StringIO
from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from trains.models import (Coach, DataSource, Journey, Reservation, Seat,
                           SeatOccupancy, Station, Train, TrainStop)
from trains.providers import (CsvProvider, LiveProvider, NotConfigured,
                              import_csv_text)
from trains.services import build_report

HEADER = "train_no,journey_date,coach,seat,from_station,to_station\n"
DAY = date(2026, 12, 22)


def statuses(report):
    return {f"{r['coach']}-{r['seat']}": r["status"] for r in report["rows"]}


class ProviderBase(TestCase):
    def setUp(self):
        self.train = Train.objects.create(number="00001", name="Test")
        for order, code in enumerate(["GWL", "VGLJ", "BINA", "BPL"]):
            station = Station.objects.create(code=code, name=code)
            TrainStop.objects.create(train=self.train, station=station, order=order,
                                     arrival=time(8 + order, 0), departure=time(8 + order, 0))
        coach = Coach.objects.create(train=self.train, number="S2", travel_class="SL")
        for number in (23, 24):
            Seat.objects.create(coach=coach, number=number, berth="LB")
        self.source = DataSource.objects.create(name="Demo", kind="SAMPLE")

    def report(self, start="GWL", end="BPL"):
        return build_report(self.train, DAY, start, end, "SL")


class CsvImportTests(ProviderBase):
    def test_imports_bookings_and_vacant_marker(self):
        report = import_csv_text(HEADER + "00001,2026-12-22,S2,23,GWL,BINA\n"
                                 "00001,2026-12-22,S2,24,,\n", self.source)
        self.assertEqual((report.seats, report.bookings, report.skipped), (2, 1, []))
        self.assertEqual(statuses(self.report()), {"S2-23": "partial", "S2-24": "vacant"})

    def test_stores_source_and_time(self):
        import_csv_text(HEADER + "00001,2026-12-22,S2,24,,\n", self.source)
        record = SeatOccupancy.objects.get()
        self.assertEqual(record.source, self.source)
        self.assertLess(timezone.now() - record.updated_at, timedelta(minutes=1))

    def test_reimport_replaces_old_bookings(self):
        import_csv_text(HEADER + "00001,2026-12-22,S2,23,GWL,BPL\n", self.source)
        import_csv_text(HEADER + "00001,2026-12-22,S2,23,BINA,BPL\n", self.source)
        self.assertEqual(Reservation.objects.count(), 1)
        self.assertEqual(statuses(self.report("GWL", "BINA"))["S2-23"], "vacant")

    def test_seats_not_in_file_are_untouched(self):
        import_csv_text(HEADER + "00001,2026-12-22,S2,23,GWL,BPL\n"
                        "00001,2026-12-22,S2,24,GWL,BPL\n", self.source)
        import_csv_text(HEADER + "00001,2026-12-22,S2,23,,\n", self.source)
        self.assertEqual(statuses(self.report()), {"S2-23": "vacant", "S2-24": "occupied"})

    def test_two_bookings_on_one_seat(self):
        import_csv_text(HEADER + "00001,2026-12-22,S2,23,GWL,VGLJ\n"
                        "00001,2026-12-22,S2,23,BINA,BPL\n", self.source)
        row = self.report()["rows"][0]
        self.assertEqual((row["status"], row["vacant"]), ("partial", "VGLJ to BINA"))

    def test_creates_the_journey_when_missing(self):
        self.assertFalse(Journey.objects.exists())
        import_csv_text(HEADER + "00001,2026-12-22,S2,24,,\n", self.source)
        self.assertEqual(Journey.objects.get().date, DAY)

    def test_codes_are_case_and_space_insensitive(self):
        report = import_csv_text(HEADER + "00001,2026-12-22,S2,23, gwl ,bina\n", self.source)
        self.assertEqual(report.seats, 1)


class RejectionTests(ProviderBase):
    def skipped(self, rows):
        return import_csv_text(HEADER + rows, self.source)

    def test_overlapping_bookings_reject_the_seat(self):
        report = self.skipped("00001,2026-12-22,S2,23,GWL,BINA\n00001,2026-12-22,S2,23,VGLJ,BPL\n")
        self.assertEqual(report.seats, 0)
        self.assertIn("overlap", report.skipped[0])
        self.assertFalse(SeatOccupancy.objects.exists())

    def test_backward_booking_is_rejected(self):
        report = self.skipped("00001,2026-12-22,S2,23,BPL,GWL\n")
        self.assertIn("against the route", report.skipped[0])

    def test_unknown_station(self):
        report = self.skipped("00001,2026-12-22,S2,23,GWL,ZZZ\n")
        self.assertIn("ZZZ is not on this train's route", report.skipped[0])

    def test_unknown_seat(self):
        report = self.skipped("00001,2026-12-22,S9,1,GWL,BPL\n")
        self.assertIn("not set up", report.skipped[0])

    def test_unknown_train(self):
        report = self.skipped("77777,2026-12-22,S2,23,GWL,BPL\n")
        self.assertIn("train 77777 not found", report.skipped[0])

    def test_half_filled_row_rejects_the_whole_seat(self):
        report = self.skipped("00001,2026-12-22,S2,23,GWL,VGLJ\n00001,2026-12-22,S2,23,BINA,\n")
        self.assertEqual(report.seats, 0)
        self.assertFalse(Reservation.objects.exists())

    def test_bad_date_and_bad_seat_are_reported_with_line_numbers(self):
        report = self.skipped("00001,22-12-2026,S2,23,GWL,BPL\n00001,2026-12-22,S2,x,GWL,BPL\n")
        self.assertEqual(len(report.skipped), 2)
        self.assertIn("line 2", report.skipped[0])
        self.assertIn("line 3", report.skipped[1])

    def test_one_bad_seat_does_not_block_a_good_one(self):
        report = self.skipped("00001,2026-12-22,S2,23,BPL,GWL\n00001,2026-12-22,S2,24,GWL,BPL\n")
        self.assertEqual(report.seats, 1)
        self.assertEqual(len(report.skipped), 1)

    def test_a_rejected_seat_keeps_its_old_data(self):
        self.skipped("00001,2026-12-22,S2,23,GWL,BPL\n")
        self.skipped("00001,2026-12-22,S2,23,BPL,GWL\n")
        self.assertEqual(statuses(self.report())["S2-23"], "occupied")

    def test_missing_columns(self):
        with self.assertRaisesMessage(ValueError, "Missing columns: coach"):
            CsvProvider("train_no,journey_date,seat,from_station,to_station\n").fetch()


class LiveProviderTests(TestCase):
    def test_live_provider_is_a_placeholder_until_configured(self):
        with self.assertRaises(NotConfigured):
            LiveProvider().fetch()


class CommandTests(ProviderBase):
    def write(self, text):
        path = Path(tempfile.mkdtemp()) / "v.csv"
        path.write_text(text)
        return str(path)

    def test_command_imports(self):
        out = StringIO()
        call_command("import_vacancy", self.write(HEADER + "00001,2026-12-22,S2,23,GWL,BPL\n"),
                     "--source", "Demo", stdout=out)
        self.assertIn("1 seats imported", out.getvalue())

    def test_command_prints_each_problem(self):
        out = StringIO()
        call_command("import_vacancy",
                     self.write(HEADER + "00001,2026-12-22,S9,1,GWL,BPL\n"),
                     "--source", "Demo", stdout=out)
        self.assertIn("0 seats imported", out.getvalue())
        self.assertIn("not set up", out.getvalue())

    def test_command_rejects_unknown_source(self):
        with self.assertRaises(CommandError):
            call_command("import_vacancy", self.write(HEADER), "--source", "Nope")


class AdminImportTests(ProviderBase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser("boss", password="Str0ng-pass-99")
        self.client.force_login(self.admin)
        self.url = reverse("admin:trains_datasource_import")

    def upload(self, text, name="v.csv"):
        return self.client.post(self.url, {
            "source": self.source.pk,
            "file": SimpleUploadedFile(name, text.encode())})

    def test_page_opens_and_button_shows_on_list(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertContains(self.client.get(reverse("admin:trains_datasource_changelist")),
                            "Import vacancy CSV")

    def test_upload_imports_and_shows_report(self):
        response = self.upload(HEADER + "00001,2026-12-22,S2,23,GWL,BPL\n00001,2026-12-22,S9,1,GWL,BPL\n")
        self.assertContains(response, "1 seats imported")
        self.assertContains(response, "not set up")
        self.assertEqual(Reservation.objects.count(), 1)

    def test_wrong_columns_show_an_error_not_a_crash(self):
        self.assertContains(self.upload("a,b\n1,2\n"), "Missing columns")

    def test_big_file_is_refused(self):
        response = self.upload("x" * (2 * 1024 * 1024 + 1))
        self.assertContains(response, "larger than 2 MB")

    def test_non_text_file_is_refused(self):
        response = self.client.post(self.url, {
            "source": self.source.pk,
            "file": SimpleUploadedFile("v.csv", b"\xff\xfe\x00bad")})
        self.assertContains(response, "UTF-8")

    def test_visitors_and_normal_users_cannot_use_it(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        user = User.objects.create_user("asha", password="Str0ng-pass-99")
        self.client.force_login(user)
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.upload(HEADER).status_code, 302)
        self.assertFalse(Reservation.objects.exists())
