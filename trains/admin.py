from django.contrib import admin

from .models import (Coach, DataSource, Journey, Reservation, Seat,
                     SeatOccupancy, Station, Train, TrainStop)

admin.site.register([Station, Train, TrainStop, Coach, Seat,
                     Journey, DataSource, SeatOccupancy, Reservation])