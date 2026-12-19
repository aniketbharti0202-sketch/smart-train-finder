import csv
import json
from pathlib import Path
from string import capwords

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import F

from trains.models import Station

MANUAL_FILE = Path(__file__).resolve().parents[2] / "fixtures" / "station_names_manual.csv"


def tidy(name):
    """GWALIOR JN becomes Gwalior Jn. Names that are not all capitals are kept."""
    name = " ".join(name.split())
    return capwords(name) if name.isupper() else name


class Command(BaseCommand):
    help = "Fills in real station names for stations that only have a code"

    def add_arguments(self, parser):
        parser.add_argument("file", help="stations.json (DataMeet, CC0)")
        parser.add_argument("--manual", default=str(MANUAL_FILE),
                            help="CSV with columns code,name for newer stations")

    @transaction.atomic
    def handle(self, *args, **options):
        with open(options["file"], encoding="utf-8") as file:
            features = json.load(file)["features"]

        names = {}
        for feature in features:
            props = feature.get("properties") or {}
            code = (props.get("code") or "").strip().upper()
            name = (props.get("name") or "").strip()
            if code and "-" not in code and name and name.upper() != code:
                names[code] = tidy(name)

        manual = Path(options["manual"])
        if manual.exists():
            with open(manual, newline="", encoding="utf-8-sig") as file:
                for row in csv.DictReader(file):
                    names[row["code"].strip().upper()] = row["name"].strip()

        # Only stations we already have, and only ones still named by their code
        updated = 0
        for station in Station.objects.filter(name=F("code")):
            new_name = names.get(station.code)
            if new_name:
                station.name = new_name
                station.save(update_fields=["name"])
                updated += 1

        still = list(Station.objects.filter(name=F("code"))
                     .order_by("code").values_list("code", flat=True))
        self.stdout.write(self.style.SUCCESS(f"{updated} station names filled in"))
        if still:
            self.stdout.write(self.style.WARNING(
                f"{len(still)} still show only the code: {', '.join(still)}. "
                "Edit them in the admin, or add them to station_names_manual.csv"))
