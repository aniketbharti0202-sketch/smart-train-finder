from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from trains.layouts import berths_for
from trains.models import Coach, Seat, Train

CLASS_OPTIONS = [("SL", "sleeper"), ("3A", "ac3"), ("2A", "ac2"), ("1A", "first")]


class Command(BaseCommand):
    help = ("Creates coaches and their seats from a standard layout. "
            "Example: generate_coaches 01028 --sleeper S1 S2 S3 --ac3 B1")

    def add_arguments(self, parser):
        parser.add_argument("train", help="Train number, e.g. 01028")
        parser.add_argument("--sleeper", nargs="*", default=[], help="Sleeper coaches, 72 berths")
        parser.add_argument("--ac3", nargs="*", default=[], help="3AC coaches, 72 berths")
        parser.add_argument("--ac2", nargs="*", default=[], help="2AC coaches, 54 berths")
        parser.add_argument("--first", nargs="*", default=[], help="1AC coaches, 24 berths")

    @transaction.atomic
    def handle(self, *args, **options):
        train = Train.objects.filter(number=options["train"]).first()
        if train is None:
            raise CommandError(f"Train {options['train']} not found. Import it first.")

        wanted = {}
        for travel_class, option in CLASS_OPTIONS:
            for name in options[option]:
                name = name.strip().upper()
                if len(name) > 5:
                    raise CommandError(f"Coach name {name} is longer than 5 characters")
                if name in wanted:
                    raise CommandError(f"Coach {name} was given twice")
                wanted[name] = travel_class
        if not wanted:
            raise CommandError("Give at least one coach, for example --sleeper S1 S2")

        coaches_made = seats_made = 0
        for name, travel_class in wanted.items():
            coach, created = Coach.objects.get_or_create(
                train=train, number=name, defaults={"travel_class": travel_class})
            if coach.travel_class != travel_class:
                raise CommandError(
                    f"Coach {name} already exists as {coach.travel_class}, not {travel_class}")
            coaches_made += created

            for number, berth in enumerate(berths_for(travel_class), start=1):
                _, made = Seat.objects.get_or_create(
                    coach=coach, number=number, defaults={"berth": berth})
                seats_made += made

        self.stdout.write(self.style.SUCCESS(
            f"{coaches_made} coaches and {seats_made} seats created for {train.number}"))
        self.stdout.write("Note: this is a standard layout, not the real composition of the train.")
