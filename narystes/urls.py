from django.urls import path

from . import views

app_name = "narystes"

urlpatterns = [
    path("", views.index, name="index"),
    path("planai/naujas/", views.plano_forma, name="plano_kurimas"),
    path("planai/<int:pk>/redaguoti/", views.plano_forma, name="plano_redagavimas"),
    path("planai/<int:pk>/deaktyvuoti/", views.plana_deaktyvuoti, name="plano_deaktyvavimas"),
]
