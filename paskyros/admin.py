from django.contrib import admin

from .models import Naudotojas, PaskyrosZetonas


@admin.register(Naudotojas)
class NaudotojasAdmin(admin.ModelAdmin):
    list_display = ("el_pastas", "vardas", "pavarde", "role", "paskyros_busena", "registruota_at", "last_login")
    list_filter = ("role", "paskyros_busena")
    search_fields = ("el_pastas", "vardas", "pavarde")
    # Slaptažodžio maiša administravimo srityje neredaguojama
    exclude = ("password",)
    readonly_fields = ("registruota_at", "last_login", "patvirtinta_at", "slaptazodis_keistas_at")


@admin.register(PaskyrosZetonas)
class PaskyrosZetonasAdmin(admin.ModelAdmin):
    list_display = ("naudotojas", "paskirtis", "galioja_iki", "panaudota_at")
    list_filter = ("paskirtis",)
    exclude = ("zetono_maisa",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
