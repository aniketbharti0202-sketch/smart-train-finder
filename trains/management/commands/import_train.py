
import csv
from datetime import datetime, time

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from trains.models import Train, Station, TrainStop


class Command(BaseCommand):
    help = "Import train timetable from CSV"

    def add_arguments(self, parser):
        parser.add_argument("csv_file", type=str)

    def handle(self, *args, **options):
        csv_file = options["csv_file"]

        try:
            with open(csv_file, "r", encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file)
                rows = list(reader)
        except FileNotFoundError:
            raise CommandError(f"CSV file not found: {csv_file}")

        if not rows:
            raise CommandError("CSV file is empty.")

        required_columns = {
            "date", "train_no", "train_name", "seq",
            "station_code", "halts_here",
            "sch_arrival", "sch_arrival_date", "sch_departure"
        }

        missing = required_columns - set(rows[0].keys())
        if missing:
            raise CommandError(
                f"Missing CSV columns: {', '.join(sorted(missing))}"
            )

        # Find the latest timetable run date
        latest_date = max(
            datetime.strptime(row["date"], "%Y-%m-%d").date()
            for row in rows
        )

        # Keep only records from the latest run
        latest_rows = [
            row for row in rows
            if datetime.strptime(row["date"], "%Y-%m-%d").date()
            == latest_date
        ]

        # Keep only stations where the train actually stops
        stops = [
            row for row in latest_rows
            if int(row["halts_here"]) == 1
        ]

        # Sort stations by their sequence number
        stops.sort(key=lambda row: float(row["seq"]))

        if not stops:
            raise CommandError("No valid train stops found.")

        # Preserve leading zero in train number
        train_number = str(int(stops[0]["train_no"])).zfill(5)
        train_name = stops[0]["train_name"].strip()

        with transaction.atomic():

            # Create train or update existing train
            train, created = Train.objects.update_or_create(
                number=train_number,
                defaults={
                    "name": train_name,
                    "timetable_date": latest_date,
                }
            )

            imported_orders = []

            for order, row in enumerate(stops, start=1):

                station_code = row["station_code"].strip()

                # Create station if it does not exist.
                # Existing station names will be preserved.
                station, _ = Station.objects.get_or_create(
                    code=station_code,
                    defaults={"name": station_code}
                )

                # Calculate journey day
                arrival_date = datetime.strptime(
                    row["sch_arrival_date"].strip(),
                    "%d %b %Y"
                ).date()

                day = (arrival_date - latest_date).days + 1

                if day < 1:
                    raise CommandError(
                        f"Invalid arrival date for {station_code}"
                    )

                # Convert time strings into Python time objects
                arrival = datetime.strptime(
                    row["sch_arrival"].strip(),
                    "%H:%M"
                ).time()

                departure = datetime.strptime(
                    row["sch_departure"].strip(),
                    "%H:%M"
                ).time()

                # Create or update each train stop
                TrainStop.objects.update_or_create(
                    train=train,
                    order=order,
                    defaults={
                        "station": station,
                        "arrival": arrival,
                        "departure": departure,
                        "day": day,
                    }
                )

                imported_orders.append(order)

            # Remove old extra stops if the timetable has fewer stops
            TrainStop.objects.filter(
                train=train,
                order__gt=len(imported_orders)
            ).delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"{train.number} {train.name}: "
                f"{len(stops)} stops, as of {latest_date}"
            )
        )
