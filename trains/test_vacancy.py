from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from trains.models import DataSource, SeatOccupancy, Train
from trains.services import MAX_LIVE_AGE, build_report


def statuses(report):
    return {f"{r['coach']}-{r['seat']}": r["status"] for r in report["rows"]}


class VacancyReportTests(TestCase):
    def setUp(self):
        call_command("seed_sample", stdout=StringIO())
        self.train = Train.objects.get(number="00001")
        self.today = timezone.localdate()

    def report(self, start, end, cls="SL"):
        return build_report(self.train, self.today, start, end, cls)

    def test_gwl_to_bpl(self):
        report = self.report("GWL", "BPL")
        self.assertEqual(report["label"], "SAMPLE")
        self.assertEqual(statuses(report), {
            "S2-23": "partial", "S2-24": "partial", "S3-41": "vacant",
            "S4-34": "partial", "S5-10": "occupied", "S5-11": "unknown"})

    def test_bina_to_bpl(self):
        self.assertEqual(statuses(self.report("BINA", "BPL")), {
            "S2-23": "vacant", "S2-24": "vacant", "S3-41": "vacant",
            "S4-34": "vacant", "S5-10": "occupied", "S5-11": "unknown"})

    def test_partial_seat_shows_station_ranges(self):
        row = next(r for r in self.report("GWL", "BPL")["rows"] if r["seat"] == 23)
        self.assertEqual(row["vacant"], "BINA to BPL")
        self.assertEqual(row["occupied"], "GWL to BINA")

    def test_seed_twice_creates_no_duplicates(self):
        call_command("seed_sample", stdout=StringIO())
        self.assertEqual(statuses(self.report("GWL", "BPL"))["S4-34"], "partial")

    def test_reseeding_keeps_data_that_was_imported_later(self):
        from trains.providers import import_csv_text
        source = DataSource.objects.get(name="Demo data")
        import_csv_text("train_no,journey_date,coach,seat,from_station,to_station\n"
                        f"00001,{self.today},S2,23,GWL,VGLJ\n", source)
        call_command("seed_sample", stdout=StringIO())      # must not crash
        row = next(r for r in self.report("GWL", "BPL")["rows"] if r["seat"] == 23)
        self.assertEqual(row["occupied"], "GWL to VGLJ")

    def test_wrong_direction_returns_none(self):
        self.assertIsNone(self.report("BPL", "GWL"))

    def test_other_class_has_no_seats(self):
        self.assertEqual(self.report("GWL", "BPL", "3A")["rows"], [])

    def test_date_without_data_is_unknown(self):
        report = build_report(self.train, self.today + timedelta(days=30),
                              "GWL", "BPL", "SL")
        self.assertEqual(set(statuses(report).values()), {"unknown"})
        self.assertEqual(report["label"], "NO DATA")

    def test_old_live_data_is_outdated_and_unknown(self):
        live = DataSource.objects.create(name="Provider", kind="LIVE")
        SeatOccupancy.objects.update(
            source=live, updated_at=timezone.now() - MAX_LIVE_AGE - timedelta(minutes=1))
        report = self.report("GWL", "BPL")
        self.assertEqual(report["label"], "OUTDATED")
        self.assertEqual(set(statuses(report).values()), {"unknown"})

    def test_fresh_live_data_is_labelled_live(self):
        live = DataSource.objects.create(name="Provider", kind="LIVE")
        SeatOccupancy.objects.update(source=live, updated_at=timezone.now())
        self.assertEqual(self.report("GWL", "BPL")["label"], "LIVE")


class PageTests(TestCase):
    def setUp(self):
        call_command("seed_sample", stdout=StringIO())

    def test_seat_page(self):
        today = timezone.localdate()
        response = self.client.get(
            f"/train/00001/?source=GWL&destination=BPL&date={today}&class=SL")
        self.assertContains(response, "S3-41")
        self.assertContains(response, "SAMPLE")

    def test_seat_page_has_coloured_clickable_seats(self):
        today = timezone.localdate()
        response = self.client.get(
            f"/train/00001/?source=GWL&destination=BPL&date={today}&class=SL")
        self.assertContains(response, 'class="seat seat-vacant"')
        self.assertContains(response, 'class="seat seat-partial"', count=3)
        self.assertContains(response, 'class="seat seat-occupied"', count=1)
        self.assertContains(response, 'class="seat seat-unknown"', count=1)
        self.assertContains(response, 'data-vacant="BINA to BPL"')
        self.assertContains(response, "Coach S2")
        self.assertContains(response, "Vacant (1)")

    def test_seat_page_has_filters(self):
        today = timezone.localdate()
        response = self.client.get(
            f"/train/00001/?source=GWL&destination=BPL&date={today}&class=SL")
        self.assertContains(response, 'id="filter-status"')
        self.assertContains(response, '<option value="S4">S4</option>')
        self.assertContains(response, '<option value="LB">Lower</option>')
        self.assertContains(response, 'data-berth-code="MB"', count=2)

    def test_seat_page_with_bad_date(self):
        response = self.client.get("/train/00001/?source=GWL&destination=BPL&date=x")
        self.assertContains(response, "Check the stations and date")

    def test_unknown_train_is_404(self):
        self.assertEqual(self.client.get("/train/99999/").status_code, 404)

    def test_search_page_links_to_seats(self):
        response = self.client.get("/?source=GWL&destination=BPL&date=2026-12-20&class=SL")
        self.assertContains(response, "/train/00001/?source=GWL")
