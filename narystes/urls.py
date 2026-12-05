from django.urls import path

from . import views

app_name = "narystes"

urlpatterns = [
    path("", views.index, name="index"),
    path("mano/", views.mano_naryste, name="mano_naryste"),
    path("planai/<int:pk>/isigyti/", views.plano_isigijimas, name="plano_isigijimas"),
    path("planai/naujas/", views.plano_forma, name="plano_kurimas"),
    path("planai/<int:pk>/redaguoti/", views.plano_forma, name="plano_redagavimas"),
    path("planai/<int:pk>/deaktyvuoti/", views.plana_deaktyvuoti, name="plano_deaktyvavimas"),
]
