import hashlib

from django.contrib.auth.views import LoginView
from django.core.cache import cache

from .forms import LoginForm

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60


def throttle_key(request, username):
    who = f"{request.META.get('REMOTE_ADDR', '')}:{username.strip().lower()}"
    return "login-fail:" + hashlib.sha256(who.encode()).hexdigest()


class ThrottledLoginView(LoginView):
    """
    Login page that slows down password guessing: after 5 wrong tries for the
    same username from the same address, login is blocked for 15 minutes.

    (The counter lives in Django's cache. It is per server process, which is
    fine for a small site. A big site would use a shared cache such as Redis.)
    """
    authentication_form = LoginForm

    def post(self, request, *args, **kwargs):
        self.key = throttle_key(request, request.POST.get("username", ""))
        if cache.get(self.key, 0) >= MAX_FAILURES:
            form = self.get_form_class()(request)
            context = self.get_context_data(form=form, blocked=True)
            return self.render_to_response(context, status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        cache.add(self.key, 0, WINDOW_SECONDS)
        try:
            cache.incr(self.key)
        except ValueError:
            cache.set(self.key, 1, WINDOW_SECONDS)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self.key)
        return super().form_valid(form)
