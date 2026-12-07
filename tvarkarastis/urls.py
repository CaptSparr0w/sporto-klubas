from django.urls import path

from . import views

app_name = "tvarkarastis"

urlpatterns = [
    path("", views.index, name="index"),
    path("<int:pk>/dalyviai/", views.dalyviai, name="dalyviai"),
    path("<int:pk>/lankomumas/", views.lankomumas, name="lankomumas"),
    path("laikai/", views.laikai, name="laikai"),
    path("laikai/naujas/", views.laiko_forma, name="laiko_kurimas"),
    path("laikai/<int:pk>/redaguoti/", views.laiko_forma, name="laiko_redagavimas"),
    path("laikai/<int:pk>/pasalinti/", views.laiko_salinimas, name="laiko_salinimas"),
    path("nauja/", views.treniruotes_forma, name="kurti"),
    path("<int:pk>/redaguoti/", views.treniruotes_forma, name="redaguoti"),
    path("<int:pk>/paskelbti/", views.veiksmas, {"veiksmas": "paskelbti"}, name="paskelbti"),
    path("<int:pk>/atsaukti/", views.veiksmas, {"veiksmas": "atsaukti"}, name="atsaukti"),
    path("<int:pk>/pasalinti/", views.veiksmas, {"veiksmas": "pasalinti"}, name="pasalinti"),
    path("pasiulymai/", views.pasiulymai, name="pasiulymai"),
    path("pasiulymai/<int:pk>/atsakyti/", views.atsakymas, name="atsakymas"),
    path("pranesimai/", views.pranesimai, name="pranesimai"),
    path("zurnalas/", views.zurnalas, name="zurnalas"),
    path("ataskaitos/", views.ataskaitos, name="ataskaitos"),
]
