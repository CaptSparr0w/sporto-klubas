from django.contrib import admin

from .models import Lankomumas, TrenerioGalimasLaikas, Treniruote


class TikPerziuraAdmin(admin.ModelAdmin):
    """Pakeitimai atliekami sistemos languose su PF1 patikra ir auditu."""
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Treniruote)
class TreniruoteAdmin(TikPerziuraAdmin):
    list_display = ("pavadinimas", "pradzia", "trukme_min", "treneris", "sale", "vietu_limitas", "busena")
    list_filter = ("busena", "sale", "treneris")
    date_hierarchy = "pradzia"


@admin.register(TrenerioGalimasLaikas)
class TrenerioGalimasLaikasAdmin(TikPerziuraAdmin):
    list_display = ("treneris", "pradzia", "pabaiga")
    list_filter = ("treneris",)


@admin.register(Lankomumas)
class LankomumasAdmin(TikPerziuraAdmin):
    list_display = ("rezervacija", "zyma", "treneris", "zymeta_at")
    list_filter = ("zyma", "treneris")
