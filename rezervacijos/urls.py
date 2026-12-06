from django.urls import path
from . import views

app_name = "rezervacijos"

urlpatterns = [
    path("", views.index, name="index"),
    path("rezervuoti/<int:treniruotes_id>/", views.rezervuoti, name="rezervuoti"),
    path("mano/", views.mano_rezervacijos, name="mano_rezervacijos"),
path("atsaukti/<int:rezervacijos_id>/", views.atsaukti, name="atsaukti"),
path("valdymas/sukurti/", views.admin_sukurti, name="admin_sukurti"),
path("valdymas/perkelti/<int:rezervacijos_id>/", views.admin_perkelti, name="admin_perkelti"),
]