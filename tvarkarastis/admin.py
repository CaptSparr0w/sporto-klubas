from django.contrib import admin

from .models import TrenerioGalimasLaikas, Treniruote


@admin.register(Treniruote)
class TreniruoteAdmin(admin.ModelAdmin):
    list_display = ("pavadinimas", "pradzia", "trukme_min", "treneris", "sale", "vietu_limitas", "busena")
    list_filter = ("busena", "sale", "treneris")
    date_hierarchy = "pradzia"


@admin.register(TrenerioGalimasLaikas)
class TrenerioGalimasLaikasAdmin(admin.ModelAdmin):
    list_display = ("treneris", "pradzia", "pabaiga")
    list_filter = ("treneris",)
