from datetime import time
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from trains.models import (FavouriteTrain, SavedSearch, Station, Train,
                           TrainStop)


def make_train(number, name, leaves, arrives):
    train = Train.objects.create(number=number, name=name)
    for order, (code, at) in enumerate([("GWL", leaves), ("BPL", arrives)]):
        station, _ = Station.objects.get_or_create(code=code, defaults={"name": code})
        TrainStop.objects.create(
            train=train, station=station, order=order, day=1,
            arrival=at if order else None, departure=at if not order else None)
    return train


class SortTests(TestCase):
    def setUp(self):
        make_train("11111", "Early Slow", time(7, 0), time(14, 0))   # 7h
        make_train("22222", "Late Fast", time(8, 0), time(13, 0))    # 5h

    def numbers(self, query):
        response = self.client.get("/?source=GWL&destination=BPL&date=2026-12-25" + query)
        return [r["train"].number for r in response.context["results"]]

    def test_default_sort_is_departure(self):
        self.assertEqual(self.numbers(""), ["11111", "22222"])

    def test_sort_by_duration(self):
        self.assertEqual(self.numbers("&sort=duration"), ["22222", "11111"])

    def test_bad_sort_falls_back_to_departure(self):
        self.assertEqual(self.numbers("&sort=banana"), ["11111", "22222"])


class AccountTests(TestCase):
    def setUp(self):
        make_train("11111", "Early Slow", time(7, 0), time(14, 0))
        self.user = User.objects.create_user("asha", password="Str0ng-pass-99")
        self.other = User.objects.create_user("ravi", password="Str0ng-pass-99")
        self.client.login(username="asha", password="Str0ng-pass-99")

    def test_register_logs_in_and_opens_dashboard(self):
        self.client.logout()
        response = self.client.post(reverse("register"), {
            "username": "newuser", "password1": "Tr4in-seat-777", "password2": "Tr4in-seat-777"})
        self.assertRedirects(response, reverse("dashboard"))
        self.assertTrue(User.objects.filter(username="newuser").exists())
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_register_with_different_passwords_fails(self):
        self.client.logout()
        response = self.client.post(reverse("register"), {
            "username": "x", "password1": "Tr4in-seat-777", "password2": "other"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="x").exists())

    def test_dashboard_needs_login(self):
        self.client.logout()
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(response, "/login/?next=/dashboard/")

    def test_login_and_logout(self):
        self.client.logout()
        response = self.client.post(reverse("login"), {
            "username": "asha", "password": "Str0ng-pass-99"})
        self.assertRedirects(response, reverse("dashboard"))
        self.client.post(reverse("logout"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_logout_needs_post(self):
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)

    def test_save_search_once(self):
        data = {"source": "gwl", "destination": "BPL", "class": "SL", "next": "/"}
        self.client.post(reverse("save_search"), data)
        self.client.post(reverse("save_search"), data)
        self.assertEqual(SavedSearch.objects.filter(user=self.user).count(), 1)

    def test_save_search_rejects_bad_stations(self):
        self.client.post(reverse("save_search"),
                         {"source": "GWL", "destination": "GWL", "class": "SL"})
        self.client.post(reverse("save_search"),
                         {"source": "XXX", "destination": "BPL", "class": "SL"})
        self.assertEqual(SavedSearch.objects.count(), 0)

    def test_save_search_limit(self):
        for i in range(20):
            station = Station.objects.create(code=f"T{i}", name="t")
            SavedSearch.objects.create(
                user=self.user, source=station,
                destination=Station.objects.get(code="BPL"), travel_class="SL")
        self.client.post(reverse("save_search"),
                         {"source": "GWL", "destination": "BPL", "class": "SL"})
        self.assertEqual(SavedSearch.objects.filter(user=self.user).count(), 20)

    def test_cannot_delete_someone_elses_search(self):
        item = SavedSearch.objects.create(
            user=self.other, source=Station.objects.get(code="GWL"),
            destination=Station.objects.get(code="BPL"), travel_class="SL")
        response = self.client.post(reverse("delete_search", args=[item.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(SavedSearch.objects.filter(pk=item.pk).exists())

    def test_delete_own_search(self):
        item = SavedSearch.objects.create(
            user=self.user, source=Station.objects.get(code="GWL"),
            destination=Station.objects.get(code="BPL"), travel_class="SL")
        self.client.post(reverse("delete_search", args=[item.pk]))
        self.assertFalse(SavedSearch.objects.filter(pk=item.pk).exists())

    def test_favourite_toggles(self):
        url = reverse("favourite", args=["11111"])
        self.client.post(url)
        self.assertEqual(FavouriteTrain.objects.filter(user=self.user).count(), 1)
        self.client.post(url)
        self.assertEqual(FavouriteTrain.objects.filter(user=self.user).count(), 0)

    def test_dashboard_shows_only_own_data(self):
        FavouriteTrain.objects.create(user=self.other, train=Train.objects.get(number="11111"))
        response = self.client.get(reverse("dashboard"))
        self.assertNotContains(response, "Early Slow")

    def test_results_show_favourite_state(self):
        FavouriteTrain.objects.create(user=self.user, train=Train.objects.get(number="11111"))
        response = self.client.get("/?source=GWL&destination=BPL&date=2026-12-25")
        self.assertContains(response, "Favourite")
        self.assertContains(response, "Save this search")

    def test_logged_out_results_ask_to_log_in(self):
        self.client.logout()
        response = self.client.get("/?source=GWL&destination=BPL&date=2026-12-25")
        self.assertContains(response, "Log in to save searches")
        self.assertNotContains(response, "Save train")

    def test_redirect_never_leaves_the_site(self):
        response = self.client.post(reverse("favourite", args=["11111"]),
                                    {"next": "https://evil.example/steal"})
        self.assertRedirects(response, reverse("dashboard"))

    def test_post_only_views_reject_get(self):
        self.assertEqual(self.client.get(reverse("save_search")).status_code, 405)
        self.assertEqual(self.client.get(reverse("favourite", args=["11111"])).status_code, 405)

    def test_anonymous_cannot_post(self):
        self.client.logout()
        self.client.post(reverse("favourite", args=["11111"]))
        self.assertEqual(FavouriteTrain.objects.count(), 0)
