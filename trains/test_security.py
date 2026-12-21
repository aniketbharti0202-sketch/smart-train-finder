import os
import subprocess
import sys
from datetime import timedelta
from io import StringIO

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from trains.auth_views import MAX_FAILURES
from trains.middleware import CONTENT_SECURITY_POLICY


class HeaderTests(TestCase):
    def setUp(self):
        call_command("seed_sample", stdout=StringIO())

    def test_public_pages_send_the_security_headers(self):
        day = timezone.localdate() + timedelta(days=1)
        for url in ("/", "/login/", "/register/", "/book/",
                    f"/train/00001/?source=GWL&destination=BPL&date={day}&class=SL"):
            response = self.client.get(url)
            self.assertEqual(response.headers["Content-Security-Policy"],
                             CONTENT_SECURITY_POLICY, url)
            self.assertEqual(response.headers["X-Frame-Options"], "DENY", url)
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff", url)
            self.assertIn("camera=()", response.headers["Permissions-Policy"], url)

    def test_policy_allows_only_our_own_scripts(self):
        self.assertIn("script-src 'self';", CONTENT_SECURITY_POLICY + ";")
        self.assertIn("object-src 'none'", CONTENT_SECURITY_POLICY)
        self.assertIn("frame-ancestors 'none'", CONTENT_SECURITY_POLICY)

    def test_our_pages_have_no_inline_scripts(self):
        """script-src 'self' would block them, so none must exist."""
        day = timezone.localdate() + timedelta(days=1)
        for url in ("/", "/login/", "/book/",
                    f"/train/00001/?source=GWL&destination=BPL&date={day}&class=SL"):
            html = self.client.get(url).content.decode()
            for tag in html.split("<script")[1:]:
                self.assertIn(" src=", tag.split(">")[0], url)
            self.assertNotIn(" onclick=", html, url)

    def test_admin_is_left_out_of_the_content_policy(self):
        self.assertNotIn("Content-Security-Policy", self.client.get("/admin/login/").headers)


class LoginThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user("asha", password="Str0ng-pass-99")
        self.url = reverse("login")

    def attempt(self, username="asha", password="wrong"):
        return self.client.post(self.url, {"username": username, "password": password})

    def test_correct_password_still_works_after_a_few_mistakes(self):
        for _ in range(MAX_FAILURES - 1):
            self.attempt()
        response = self.attempt(password="Str0ng-pass-99")
        self.assertRedirects(response, reverse("dashboard"))

    def test_too_many_mistakes_block_even_the_right_password(self):
        for _ in range(MAX_FAILURES):
            self.assertEqual(self.attempt().status_code, 200)
        response = self.attempt(password="Str0ng-pass-99")
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Too many failed attempts", status_code=429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_other_usernames_are_not_blocked(self):
        User.objects.create_user("ravi", password="Str0ng-pass-99")
        for _ in range(MAX_FAILURES):
            self.attempt()
        self.assertRedirects(self.attempt("ravi", "Str0ng-pass-99"), reverse("dashboard"))

    def test_success_resets_the_counter(self):
        for _ in range(MAX_FAILURES - 1):
            self.attempt()
        self.attempt(password="Str0ng-pass-99")
        self.client.logout()
        for _ in range(MAX_FAILURES - 1):
            self.assertEqual(self.attempt().status_code, 200)

    def test_username_case_cannot_dodge_the_limit(self):
        for _ in range(MAX_FAILURES):
            self.attempt("ASHA")
        self.assertEqual(self.attempt("asha", "Str0ng-pass-99").status_code, 429)

    def test_strange_usernames_do_not_crash(self):
        for name in ("", " ", "a" * 5000, "x y\tz", "\u0928\u092e\u0938\u094d\u0924\u0947"):
            self.assertEqual(self.attempt(name).status_code, 200)


class AccessTests(TestCase):
    def test_account_pages_need_login(self):
        for name, args in (("dashboard", []),):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 302)

    def test_state_changing_pages_refuse_get_requests(self):
        self.client.force_login(User.objects.create_user("asha", password="x"))
        for url in ("/saved-search/add/", "/saved-search/1/delete/", "/favourite/00001/", "/logout/"):
            self.assertEqual(self.client.get(url).status_code, 405, url)

    def test_forms_reject_missing_csrf_tokens(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/login/", {"username": "a", "password": "b"}).status_code, 403)
        self.assertEqual(client.post("/register/", {"username": "a"}).status_code, 403)

    def test_admin_needs_a_staff_account(self):
        self.client.force_login(User.objects.create_user("asha", password="x"))
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_error_pages_do_not_leak_details(self):
        self.assertEqual(self.client.get("/no-such-page/").status_code, 404)
        self.assertEqual(self.client.get("/train/99999/").status_code, 404)

    def test_no_personal_passenger_fields_exist(self):
        from django.apps import apps
        banned = {"name", "phone", "mobile", "email", "age", "gender", "address", "pnr"}
        for model in apps.get_app_config("trains").get_models():
            fields = {f.name for f in model._meta.get_fields()}
            if model.__name__ in ("Reservation", "SeatOccupancy", "Seat", "Journey"):
                self.assertFalse(fields & banned, model.__name__)


class SettingsTests(TestCase):
    def run_check(self, **env):
        base = {k: v for k, v in os.environ.items()
                if k not in ("DEBUG", "SECRET_KEY", "ALLOWED_HOSTS")}
        base.update(env)
        return subprocess.run(
            [sys.executable, "manage.py", "check", "--deploy"], cwd=settings.BASE_DIR,
            env=base, capture_output=True, text=True, timeout=120)

    def test_production_settings_pass_the_deploy_check(self):
        result = self.run_check(DEBUG="False", ALLOWED_HOSTS="example.com",
                                SECRET_KEY="k" * 10 + "aB3$xY9!" * 6)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no issues", result.stdout + result.stderr)

    def test_production_refuses_to_start_without_a_secret_key(self):
        result = self.run_check(DEBUG="False", ALLOWED_HOSTS="example.com", SECRET_KEY="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SECRET_KEY", result.stderr)

    def test_switches_are_off_unless_explicitly_turned_on(self):
        from config.settings import env_bool, env_list
        os.environ.pop("SOME_UNSET_SWITCH", None)
        self.assertFalse(env_bool("SOME_UNSET_SWITCH"))
        for text, expected in (("True", True), ("yes", True), ("1", True),
                               ("False", False), ("0", False), ("banana", False)):
            os.environ["SOME_UNSET_SWITCH"] = text
            self.assertEqual(env_bool("SOME_UNSET_SWITCH"), expected, text)
        os.environ["SOME_UNSET_SWITCH"] = " a.com , ,b.com "
        self.assertEqual(env_list("SOME_UNSET_SWITCH"), ["a.com", "b.com"])
        del os.environ["SOME_UNSET_SWITCH"]
