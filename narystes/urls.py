from django.urls import path

from . import views

app_name = "narystes"

urlpatterns = [
    path("", views.index, name="index"),
]
