from datetime import timedelta
from io import StringIO
from urllib.parse import urlparse

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from trains.booking import ALLOWED_HOSTS, OFFICIAL_LINKS


class OfficialLinkTests(TestCase):
    def test_every_link_is_https_and_on_an_expected_site(self):
        for key, link in OFFICIAL_LINKS.items():
            parts = urlparse(link["url"])
            self.assertEqual(parts.scheme, "https", key)
            self.assertIn(parts.hostname, ALLOWED_HOSTS, key)


class BookingPageTests(TestCase):
    def setUp(self):
        call_command("seed_sample", stdout=StringIO())
        self.day = timezone.localdate() + timedelta(days=1)
        self.url = reverse("book")
        self.params = f"?train=00001&source=GWL&destination=BPL&date={self.day}&class=SL"

    def test_page_opens_without_any_details(self):
        response = self.client.get(self.url)
        self.assertContains(response, "does not sell tickets or take payments")
        self.assertContains(response, "Unreserved (General) ticket")

    def test_shows_the_journey(self):
        response = self.client.get(self.url + self.params)
        self.assertContains(response, "00001 Sample Express")
        self.assertContains(response, "GWL to BPL")

    def test_sample_data_is_called_not_live(self):
        response = self.client.get(self.url + self.params)
        self.assertContains(response, "<strong>SAMPLE</strong>")
        self.assertContains(response, "not live")
        self.assertContains(response, "1 fully vacant seat.")

    def test_official_links_open_safely(self):
        html = self.client.get(self.url).content.decode()
        for link in OFFICIAL_LINKS.values():
            self.assertIn(link["url"], html)
        self.assertEqual(html.count('target="_blank"'), html.count('rel="noopener noreferrer"'))

    def test_visitor_cannot_inject_a_link(self):
        response = self.client.get(
            self.url + self.params + "&next=https://evil.example&url=https://evil.example")
        self.assertNotContains(response, "evil.example")

    def test_input_is_escaped(self):
        response = self.client.get(
            self.url + "?train=00001&source=%3Cscript%3Ex%3C/script%3E&destination=BPL")
        self.assertContains(response, "&lt;SCRIPT&gt;X&lt;/SCRIPT&gt;")
        self.assertNotContains(response, "<SCRIPT>X")

    def test_bad_input_does_not_crash(self):
        for query in ("?train=99999", "?train=00001&date=nonsense", "?class=ZZ",
                      f"?train=00001&source=BPL&destination=GWL&date={self.day}"):
            self.assertEqual(self.client.get(self.url + query).status_code, 200, query)

    def test_search_results_and_seat_page_link_here(self):
        results = self.client.get(f"/?source=GWL&destination=BPL&date={self.day}&class=SL")
        self.assertContains(results, "Book on official site")
        self.assertContains(results, "/book/?train=00001")
        seats = self.client.get(
            f"/train/00001/?source=GWL&destination=BPL&date={self.day}&class=SL")
        self.assertContains(seats, "/book/?train=00001")
