from django.shortcuts import render

from .models import Station, TrainStop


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
        "classes": [("SL", "Sleeper (SL)"), ("3A", "AC 3 Tier (3A)"),
                    ("2A", "AC 2 Tier (2A)"), ("1A", "AC First Class (1A)")],
        "searched": searched,
        "results": find_trains(source, destination) if searched else [],
    })
