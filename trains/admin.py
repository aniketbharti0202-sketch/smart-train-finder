from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import path

from .forms import VacancyImportForm
from .models import (Coach, DataSource, FavouriteTrain, Journey, Reservation,
                     SavedSearch, Seat, SeatOccupancy, Station, Train, TrainStop)
from .providers import import_csv_text

# raw_id_fields shows a number box (with a search pop-up) instead of a dropdown
# holding every row of a big table. With about 100,000 bookings, a dropdown made the
# add page take 5 seconds and 8,900 queries. A number box takes 3 queries.
#
# We do not need list_select_related: when list_display contains a foreign key,
# Django already joins the related rows, so the list pages stay at about 5 queries.


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


@admin.register(Train)
class TrainAdmin(admin.ModelAdmin):
    list_display = ("number", "name", "timetable_date")
    search_fields = ("number", "name")


@admin.register(TrainStop)
class TrainStopAdmin(admin.ModelAdmin):
    list_display = ("train", "order", "station", "arrival", "departure", "day")
    search_fields = ("train__number", "station__code", "station__name")
    raw_id_fields = ("train", "station")


@admin.register(Coach)
class CoachAdmin(admin.ModelAdmin):
    list_display = ("train", "number", "travel_class")
    list_filter = ("travel_class",)
    search_fields = ("train__number", "number")
    raw_id_fields = ("train",)


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ("coach", "number", "berth")
    list_filter = ("berth",)
    search_fields = ("coach__train__number", "coach__number")
    raw_id_fields = ("coach",)


@admin.register(Journey)
class JourneyAdmin(admin.ModelAdmin):
    list_display = ("train", "date")
    date_hierarchy = "date"
    search_fields = ("train__number",)
    raw_id_fields = ("train",)


@admin.register(SeatOccupancy)
class SeatOccupancyAdmin(admin.ModelAdmin):
    list_display = ("seat", "journey", "source", "updated_at")
    list_filter = ("source",)
    raw_id_fields = ("seat", "journey")


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("seat", "journey", "from_stop", "to_stop")
    raw_id_fields = ("seat", "journey", "from_stop", "to_stop")


@admin.register(SavedSearch)
class SavedSearchAdmin(admin.ModelAdmin):
    list_display = ("user", "source", "destination", "travel_class", "created_at")
    raw_id_fields = ("user", "source", "destination")


@admin.register(FavouriteTrain)
class FavouriteTrainAdmin(admin.ModelAdmin):
    list_display = ("user", "train", "created_at")
    raw_id_fields = ("user", "train")


@admin.register(DataSource)
class DataSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "kind")
    change_list_template = "admin/trains/datasource/change_list.html"

    def get_urls(self):
        extra = [path("import-vacancy/", self.admin_site.admin_view(self.import_view),
                      name="trains_datasource_import")]
        return extra + super().get_urls()

    def import_view(self, request):
        if not self.has_change_permission(request):
            raise PermissionDenied

        form = VacancyImportForm(request.POST or None, request.FILES or None)
        report, error = None, None
        if request.method == "POST" and form.is_valid():
            try:
                report = import_csv_text(form.cleaned_data["file"], form.cleaned_data["source"])
            except ValueError as problem:
                error = str(problem)

        return render(request, "admin/trains/datasource/import_vacancy.html", {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Import vacancy CSV",
            "form": form,
            "report": report,
            "error": error,
        })
