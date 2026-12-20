from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import LoginForm

urlpatterns = [
    path("", views.home, name="home"),
    path("train/<str:number>/", views.seats, name="seats"),
    path("book/", views.book, name="book"),

    path("register/", views.register, name="register"),
    path("login/", auth_views.LoginView.as_view(authentication_form=LoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("dashboard/", views.dashboard, name="dashboard"),
    path("saved-search/add/", views.save_search, name="save_search"),
    path("saved-search/<int:pk>/delete/", views.delete_search, name="delete_search"),
    path("favourite/<str:number>/", views.toggle_favourite, name="favourite"),
]
