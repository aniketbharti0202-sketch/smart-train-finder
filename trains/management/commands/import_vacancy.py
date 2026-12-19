from django.core.management.base import BaseCommand, CommandError

from trains.models import DataSource
from trains.providers import import_csv_text


class Command(BaseCommand):
    help = "Imports seat bookings from a vacancy CSV file"

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--source", required=True, help="Name of a DataSource")

    def handle(self, *args, **options):
        source = DataSource.objects.filter(name=options["source"]).first()
        if source is None:
            names = ", ".join(DataSource.objects.values_list("name", flat=True))
            raise CommandError(f"No DataSource called '{options['source']}'. Existing: {names}")

        try:
            with open(options["file"], encoding="utf-8-sig") as file:
                report = import_csv_text(file.read(), source)
        except (OSError, ValueError) as error:
            raise CommandError(str(error))

        self.stdout.write(self.style.SUCCESS(report.summary()))
        for problem in report.skipped:
            self.stdout.write(self.style.WARNING(problem))
