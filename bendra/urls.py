from django.urls import path

from . import views

app_name = "bendra"

urlpatterns = [
    path("", views.pradzia, name="pradzia"),
    path("klientas/", views.kliento_pradzia, name="kliento_pradzia"),
    path("treneris/", views.trenerio_pradzia, name="trenerio_pradzia"),
    path("administravimas/", views.administratoriaus_pradzia, name="administratoriaus_pradzia"),
]
