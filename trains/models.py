from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Station(models.Model):
    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.name} ({self.code})"


class Train(models.Model):
    number = models.CharField(max_length=5, unique=True)
    name = models.CharField(max_length=100)
    timetable_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.number} {self.name}"


class TrainStop(models.Model):
    train = models.ForeignKey(Train, on_delete=models.CASCADE, related_name="stops")
    station = models.ForeignKey(Station, on_delete=models.PROTECT)
    order = models.PositiveIntegerField()
    arrival = models.TimeField(null=True, blank=True)
    departure = models.TimeField(null=True, blank=True)
    day = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["train", "order"]
        constraints = [
            models.UniqueConstraint(fields=["train", "order"], name="unique_stop_order"),
            models.UniqueConstraint(fields=["train", "station"], name="unique_stop_station"),
        ]

    def __str__(self):
        return f"{self.train.number} #{self.order} {self.station.code}"


class Coach(models.Model):
    CLASSES = [
        ("SL", "Sleeper"),
        ("3A", "AC 3 Tier"),
        ("2A", "AC 2 Tier"),
        ("1A", "AC First Class")
    ]

    train = models.ForeignKey(Train, on_delete=models.CASCADE, related_name="coaches")
    number = models.CharField(max_length=5)
    travel_class = models.CharField(max_length=2, choices=CLASSES)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["train", "number"], name="unique_coach"),
        ]
        verbose_name_plural = "Coaches"

    def __str__(self):
        return f"{self.train.number} {self.number}"


class Seat(models.Model):
    BERTHS = [
        ("LB", "Lower"),
        ("MB", "Middle"),
        ("UB", "Upper"),
        ("SL", "Side Lower"),
        ("SU", "Side Upper")
    ]

    coach = models.ForeignKey(Coach, on_delete=models.CASCADE, related_name="seats")
    number = models.PositiveSmallIntegerField()
    berth = models.CharField(max_length=2, choices=BERTHS)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["coach", "number"], name="unique_seat"),
        ]

    def __str__(self):
        return f"{self.coach} seat {self.number}"


class Journey(models.Model):
    train = models.ForeignKey(Train, on_delete=models.CASCADE, related_name="journeys")
    date = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["train", "date"], name="unique_journey"),
        ]

    def __str__(self):
        return f"{self.train.number} on {self.date}"


class DataSource(models.Model):
    KINDS = [
        ("SAMPLE", "Sample"),
        ("LIVE", "Live")
    ]

    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=6, choices=KINDS, default="SAMPLE")

    def __str__(self):
        return f"{self.name} ({self.kind})"


class SeatOccupancy(models.Model):
    """Says that we have data for this seat on this journey, and how fresh it is."""
    journey = models.ForeignKey(Journey, on_delete=models.CASCADE)
    seat = models.ForeignKey(Seat, on_delete=models.CASCADE)
    source = models.ForeignKey(DataSource, on_delete=models.PROTECT)
    updated_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["journey", "seat"], name="unique_seat_data"),
        ]
        verbose_name_plural = "Seat occupancies"

    def __str__(self):
        return f"{self.seat}, {self.journey}"


class Reservation(models.Model):
    journey = models.ForeignKey(Journey, on_delete=models.CASCADE)
    seat = models.ForeignKey(Seat, on_delete=models.CASCADE)
    from_stop = models.ForeignKey(
        TrainStop, on_delete=models.RESTRICT, related_name="boardings"
    )
    to_stop = models.ForeignKey(
        TrainStop, on_delete=models.RESTRICT, related_name="leavings"
    )

    def clean(self):
        if not (self.journey_id and self.seat_id and self.from_stop_id and self.to_stop_id):
            return

        train = self.journey.train

        if (
            self.seat.coach.train != train
            or self.from_stop.train != train
            or self.to_stop.train != train
        ):
            raise ValidationError("Seat and stops must belong to the journey's train.")

        if self.from_stop.order >= self.to_stop.order:
            raise ValidationError("Boarding stop must come before destination stop.")

        clash = Reservation.objects.filter(
            journey=self.journey,
            seat=self.seat,
            from_stop__order__lt=self.to_stop.order,
            to_stop__order__gt=self.from_stop.order,
        ).exclude(pk=self.pk)

        if clash.exists():
            raise ValidationError("This seat is already reserved for part of this journey.")

    def __str__(self):
        return f"{self.seat}: {self.from_stop.station.code} to {self.to_stop.station.code}"


class SavedSearch(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="saved_searches")
    source = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="+")
    destination = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="+")
    travel_class = models.CharField(max_length=2, choices=Coach.CLASSES, default="SL")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "source", "destination", "travel_class"],
                name="unique_saved_search"),
        ]

    def __str__(self):
        return f"{self.user} {self.source.code} to {self.destination.code} {self.travel_class}"


class FavouriteTrain(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="favourite_trains")
    train = models.ForeignKey(Train, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "train"], name="unique_favourite"),
        ]

    def __str__(self):
        return f"{self.user} likes {self.train}"
