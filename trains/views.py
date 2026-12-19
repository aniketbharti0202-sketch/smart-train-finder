from datetime import date

from django.shortcuts import get_object_or_404, render

from .models import Station, Train, TrainStop
from .services import build_report


def duration_text(start, end):
    minutes = ((end.day - start.day) * 24 * 60
               + (end.arrival.hour * 60 + end.arrival.minute)
               - (start.departure.hour * 60 + start.departure.minute))
    return f"{minutes // 60}h {minutes % 60}m"


def find_trains(source, destination):
    starts = TrainStop.objects.filter(
        station__code=source, departure__isnull=False).select_related("train")
    ends = {
        stop.train_id: stop
        for stop in TrainStop.objects.filter(
            station__code=destination, arrival__isnull=False)
    }
    results = []
    for start in starts:
        end = ends.get(start.train_id)
        if end and start.order < end.order:
            results.append({"train": start.train, "start": start, "end": end,
                            "duration": duration_text(start, end)})
    return sorted(results, key=lambda result: result["start"].departure)


CLASSES = [("SL", "Sleeper (SL)"), ("3A", "AC 3 Tier (3A)"),
           ("2A", "AC 2 Tier (2A)"), ("1A", "AC First Class (1A)")]


def home(request):
    source = request.GET.get("source", "").strip().upper()
    destination = request.GET.get("destination", "").strip().upper()
    searched = bool(source and destination)

    return render(request, "trains/home.html", {
        "stations": Station.objects.order_by("name"),
        "source": source,
        "destination": destination,
        "date": request.GET.get("date", ""),
        "travel_class": request.GET.get("class", "SL"),
        "classes": CLASSES,
        "searched": searched,
        "results": find_trains(source, destination) if searched else [],
    })


def seats(request, number):
    train = get_object_or_404(Train, number=number)
    source = request.GET.get("source", "").strip().upper()
    destination = request.GET.get("destination", "").strip().upper()
    travel_class = request.GET.get("class", "SL")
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
