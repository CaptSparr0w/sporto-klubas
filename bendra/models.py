"""
Lentelė VEIKSMŲ ŽURNALAS (ER diagrama, 11 pav.; PF6, NR30).

Objekto tipas ir ID nėra išorinis raktas, todėl įrašas išlieka ir tada,
kai pakeistas objektas fiziškai pašalinamas (DR15).
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class VeiksmuZurnalas(models.Model):
    class Veiksmas(models.TextChoices):
        SUKURTA = "sukurta", "Sukurta"
        PAKEISTA = "pakeista", "Pakeista"
        ATSAUKTA = "atsaukta", "Atšaukta"
        PASALINTA = "pasalinta", "Pašalinta"

    iraso_id = models.AutoField(primary_key=True)
    vykdytojas = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="vykdytojo_id",
        related_name="atlikti_veiksmai",
        verbose_name="Vykdytojas",
    )
    veiksmas = models.CharField("Veiksmas", max_length=40, choices=Veiksmas.choices)
    objekto_tipas = models.CharField("Objekto tipas", max_length=40)
    objekto_id = models.IntegerField("Objekto ID")
    veiksmo_laikas = models.DateTimeField("Veiksmo laikas", default=timezone.now)

    class Meta:
        db_table = "veiksmu_zurnalas"
        verbose_name = "veiksmų žurnalo įrašas"
        verbose_name_plural = "veiksmų žurnalas"
        ordering = ["-veiksmo_laikas"]
        indexes = [models.Index(fields=["objekto_tipas", "objekto_id"], name="zurnalas_objektas_idx")]

    def __str__(self):
        laikas = timezone.localtime(self.veiksmo_laikas)
        return f"{laikas:%Y-%m-%d %H:%M} {self.vykdytojas.el_pastas}: {self.veiksmas} {self.objekto_tipas} #{self.objekto_id}"
