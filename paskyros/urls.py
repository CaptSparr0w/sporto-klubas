from django.urls import path

from . import views

app_name = "paskyros"

urlpatterns = [
    path("registracija/", views.registracija, name="registracija"),
    path("prisijungimas/", views.prisijungimas, name="prisijungimas"),
    path("prisijungimas/kodas/", views.admin_kodas, name="admin_kodas"),
    path("atsijungimas/", views.atsijungimas, name="atsijungimas"),
    path("patvirtinti/is-naujo/", views.siusti_patvirtinima_is_naujo, name="patvirtinimas_is_naujo"),
    path("patvirtinti/<str:zetonas>/", views.patvirtinti_el_pasta, name="patvirtinti_el_pasta"),
    path("slaptazodis/pamirsau/", views.slaptazodzio_priminimas, name="slaptazodzio_priminimas"),
    path("slaptazodis/atkurti/<str:zetonas>/", views.slaptazodzio_atkurimas, name="slaptazodzio_atkurimas"),
    path("profilis/", views.profilis, name="profilis"),
    path("administravimas/naudotojai/", views.naudotoju_sarasas, name="naudotoju_sarasas"),
    path("administravimas/naudotojai/naujas/", views.naudotojo_kurimas, name="naudotojo_kurimas"),
    path("administravimas/naudotojai/<int:pk>/", views.naudotojo_redagavimas, name="naudotojo_redagavimas"),
]
