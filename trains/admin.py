from django.contrib import admin

from .models import (Coach, DataSource, FavouriteTrain, Journey, Reservation,
                     SavedSearch, Seat, SeatOccupancy, Station, Train, TrainStop)

admin.site.register([Station, Train, TrainStop, Coach, Seat, Journey, DataSource,
                     SeatOccupancy, Reservation, SavedSearch, FavouriteTrain])
