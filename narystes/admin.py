from django.contrib import admin

from .models import Mokejimas, Naryste, NarystesPlanas


@admin.register(NarystesPlanas)
class NarystesPlanasAdmin(admin.ModelAdmin):
    list_display = ("pavadinimas", "trukme_dienomis", "kaina", "busena")
    list_filter = ("busena",)


@admin.register(Naryste)
class NarysteAdmin(admin.ModelAdmin):
    list_display = ("klientas", "planas", "busena", "galioja_nuo", "galioja_iki")
    list_filter = ("busena", "planas")
    search_fields = ("klientas__el_pastas", "klientas__vardas", "klientas__pavarde")


@admin.register(Mokejimas)
class MokejimasAdmin(admin.ModelAdmin):
    list_display = ("mokejimo_id", "naryste", "paskirtis", "busena", "suma", "inicijuota_at")
    list_filter = ("busena", "paskirtis")
