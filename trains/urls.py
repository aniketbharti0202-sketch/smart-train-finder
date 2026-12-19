from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("train/<str:number>/", views.seats, name="seats"),
]
