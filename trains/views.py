from datetime import date
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .booking import OFFICIAL_LINKS
from .forms import RegisterForm
from .models import FavouriteTrain, SavedSearch, Station, Train, TrainStop
from .services import build_report

CLASSES = [("SL", "Sleeper (SL)"), ("3A", "AC 3 Tier (3A)"),
           ("2A", "AC 2 Tier (2A)"), ("1A", "AC First Class (1A)")]
VALID_CLASSES = {code for code, _ in CLASSES}
MAX_SAVED_SEARCHES = 20
TIMETABLE_MAX_AGE_DAYS = 120  # older timetables are marked OUTDATED


def duration_minutes(start, end):
    return ((end.day - start.day) * 24 * 60
            + (end.arrival.hour * 60 + end.arrival.minute)
            - (start.departure.hour * 60 + start.departure.minute))


def find_trains(source, destination, sort="departure"):
    starts = TrainStop.objects.filter(
        station__code=source, departure__isnull=False).select_related("train")
    ends = {
        stop.train_id: stop
        for stop in TrainStop.objects.filter(
            station__code=destination, arrival__isnull=False)
    }
    today = timezone.localdate()
    results = []
    for start in starts:
        end = ends.get(start.train_id)
        if end and start.order < end.order:
            minutes = duration_minutes(start, end)
            stamped = start.train.timetable_date
            results.append({"train": start.train, "start": start, "end": end,
                            "minutes": minutes,
                            "timetable_old": bool(stamped) and
                            (today - stamped).days > TIMETABLE_MAX_AGE_DAYS,
                            "duration": f"{minutes // 60}h {minutes % 60}m"})

    if sort == "duration":
        return sorted(results, key=lambda r: (r["minutes"], r["start"].departure))
    return sorted(results, key=lambda r: (r["start"].departure, r["minutes"]))


def clean_class(value):
    return value if value in VALID_CLASSES else "SL"


def home(request):
    source = request.GET.get("source", "").strip().upper()
    destination = request.GET.get("destination", "").strip().upper()
    travel_class = clean_class(request.GET.get("class", "SL"))
    travel_date = request.GET.get("date", "")
    sort = request.GET.get("sort", "departure")
    if sort not in ("departure", "duration"):
        sort = "departure"
    searched = bool(source and destination)

    favourites = set()
    if request.user.is_authenticated:
        favourites = set(FavouriteTrain.objects.filter(
            user=request.user).values_list("train__number", flat=True))

    return render(request, "trains/home.html", {
        "stations": Station.objects.order_by("name"),
        "source": source,
        "destination": destination,
        "date": travel_date,
        "travel_class": travel_class,
        "classes": CLASSES,
        "sort": sort,
        "query": urlencode({"source": source, "destination": destination,
                            "date": travel_date, "class": travel_class}),
        "searched": searched,
        "results": find_trains(source, destination, sort) if searched else [],
        "favourites": favourites,
    })


def seats(request, number):
    train = get_object_or_404(Train, number=number)
    source = request.GET.get("source", "").strip().upper()
    destination = request.GET.get("destination", "").strip().upper()
    travel_class = clean_class(request.GET.get("class", "SL"))
    date_text = request.GET.get("date", "")

    try:
        travel_date = date.fromisoformat(date_text)
    except ValueError:
        travel_date = None

    report = None
    if travel_date:
        report = build_report(train, travel_date, source, destination, travel_class)

    return render(request, "trains/seats.html", {
        "train": train,
        "source": source,
        "destination": destination,
        "date": date_text,
        "travel_class": travel_class,
        "report": report,
    })


def book(request):
    """Tells the visitor where to buy a ticket. Sells nothing itself."""
    number = request.GET.get("train", "").strip()
    train = Train.objects.filter(number=number).first() if number else None
    source = request.GET.get("source", "").strip().upper()
    destination = request.GET.get("destination", "").strip().upper()
    travel_class = clean_class(request.GET.get("class", "SL"))
    date_text = request.GET.get("date", "")

    try:
        travel_date = date.fromisoformat(date_text)
    except ValueError:
        travel_date = None

    label = vacant = None
    if train and travel_date and source and destination:
        report = build_report(train, travel_date, source, destination, travel_class)
        if report:
            label, vacant = report["label"], report["counts"]["vacant"]

    return render(request, "trains/book.html", {
        "train": train,
        "source": source,
        "destination": destination,
        "date": travel_date,
        "travel_class": travel_class,
        "label": label,
        "vacant": vacant,
        "links": OFFICIAL_LINKS,
    })


# ---------- accounts ----------

def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Account created. Welcome!")
        return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form})


def go_back(request):
    """Return to the page the form came from, but never to another website."""
    target = request.POST.get("next", "")
    allowed = url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure())
    return redirect(target if allowed else "dashboard")


@login_required
def dashboard(request):
    return render(request, "trains/dashboard.html", {
        "searches": SavedSearch.objects.filter(
            user=request.user).select_related("source", "destination"),
        "favourites": FavouriteTrain.objects.filter(
            user=request.user).select_related("train"),
        "today": timezone.localdate().isoformat(),
    })


@login_required
@require_POST
def save_search(request):
    source = Station.objects.filter(code=request.POST.get("source", "").upper()).first()
    destination = Station.objects.filter(
        code=request.POST.get("destination", "").upper()).first()
    travel_class = clean_class(request.POST.get("class", "SL"))

    if not source or not destination or source == destination:
        messages.error(request, "Could not save: check the stations.")
    elif SavedSearch.objects.filter(user=request.user).count() >= MAX_SAVED_SEARCHES:
        messages.error(request, f"You can save up to {MAX_SAVED_SEARCHES} searches.")
    else:
        _, created = SavedSearch.objects.get_or_create(
            user=request.user, source=source, destination=destination,
            travel_class=travel_class)
        messages.success(request, "Search saved." if created else "Already saved.")
    return go_back(request)


@login_required
@require_POST
def delete_search(request, pk):
    get_object_or_404(SavedSearch, pk=pk, user=request.user).delete()
    messages.success(request, "Saved search removed.")
    return go_back(request)


@login_required
@require_POST
def toggle_favourite(request, number):
    train = get_object_or_404(Train, number=number)
    favourite, created = FavouriteTrain.objects.get_or_create(
        user=request.user, train=train)
    if created:
        messages.success(request, f"{train.number} added to favourites.")
    else:
        favourite.delete()
        messages.success(request, f"{train.number} removed from favourites.")
    return go_back(request)
