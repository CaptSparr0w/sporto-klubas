from django.contrib import admin

from .models import Rezervacija


@admin.register(Rezervacija)
class RezervacijaAdmin(admin.ModelAdmin):
    list_display = ("rezervacijos_id", "klientas", "treniruote", "busena", "sukurta_at")
    list_filter = ("busena",)
    search_fields = ("klientas__el_pastas", "klientas__pavarde", "treniruote__pavadinimas")
