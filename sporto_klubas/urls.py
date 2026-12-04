from django.contrib import admin
from django.contrib.auth.decorators import login_required
from django.urls import include, path

# Į Django administravimo sritį prisijungiama tik per sistemos prisijungimo langą,
# kad administratoriui visada būtų taikoma dviejų faktorių autentifikacija (NR29).
admin.site.login = login_required(admin.site.login)
admin.site.site_header = "Sporto klubo IS administravimas"
admin.site.site_title = "Sporto klubo IS"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("bendra.urls")),
    path("paskyra/", include("paskyros.urls")),
    path("narystes/", include("narystes.urls")),
    path("rezervacijos/", include("rezervacijos.urls")),
    path("tvarkarastis/", include("tvarkarastis.urls")),
]
