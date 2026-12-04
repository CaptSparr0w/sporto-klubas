from django.urls import path

from . import views

app_name = "rezervacijos"

urlpatterns = [
    path("", views.index, name="index"),
]
