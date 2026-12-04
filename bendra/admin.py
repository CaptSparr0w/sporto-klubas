from django.contrib import admin

from .models import VeiksmuZurnalas


@admin.register(VeiksmuZurnalas)
class VeiksmuZurnalasAdmin(admin.ModelAdmin):
    list_display = ("veiksmo_laikas", "vykdytojas", "veiksmas", "objekto_tipas", "objekto_id")
    list_filter = ("veiksmas", "objekto_tipas")

    # Žurnalo įrašai tik skaitomi
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
