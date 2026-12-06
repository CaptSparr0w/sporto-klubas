from django.urls import path

from . import views

app_name = "narystes"

urlpatterns = [
    path("", views.index, name="index"),
    path("mano/", views.mano_naryste, name="mano_naryste"),
    path("mano/<int:pk>/pakartoti-mokejima/", views.pakartoti_mokejima, name="pakartoti_mokejima"),
    path("mano/<int:pk>/pratesti/", views.narystes_pratesimas, name="narystes_pratesimas"),
    path("mano/<int:pk>/pratesti/<int:plano_id>/", views.narystes_pratesimas, name="pratesimo_patvirtinimas"),
    path("mokejimai/<int:pk>/imitacija/", views.mokejimo_imitacija, name="mokejimo_imitacija"),
    path("planai/<int:pk>/isigyti/", views.plano_isigijimas, name="plano_isigijimas"),
    path("planai/naujas/", views.plano_forma, name="plano_kurimas"),
    path("planai/<int:pk>/redaguoti/", views.plano_forma, name="plano_redagavimas"),
    path("planai/<int:pk>/deaktyvuoti/", views.plana_deaktyvuoti, name="plano_deaktyvavimas"),
]
