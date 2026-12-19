from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import path

from .forms import VacancyImportForm
from .models import (Coach, DataSource, FavouriteTrain, Journey, Reservation,
                     SavedSearch, Seat, SeatOccupancy, Station, Train, TrainStop)
from .providers import import_csv_text

admin.site.register([Station, Train, TrainStop, Coach, Seat, Journey,
                     SeatOccupancy, Reservation, SavedSearch, FavouriteTrain])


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
