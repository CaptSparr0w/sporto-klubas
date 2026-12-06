"""
Lentelė REZERVACIJA (ER diagrama, 11 pav.). Ji susieja klientą ir treniruotę (ryšys N:M).

Lentelę sukūrė 1 žmogus, o rezervavimą (DR16–DR22) programuoja 3 žmogus.

Pastaba dėl NR15: MySQL nepalaiko dalinių (sąlyginių) unikalumo apribojimų, todėl
taisyklė „viena aktyvi rezervacija kliento ir treniruotės porai“ ir vietų limitas
turi būti tikrinami rezervacijos kūrimo transakcijoje (transaction.atomic +
select_for_update() treniruotės įrašui).
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Rezervacija(models.Model):
    class Busena(models.TextChoices):
        AKTYVI = "aktyvi", "Aktyvi"
        ATSAUKTA = "atsaukta", "Atšaukta"

    rezervacijos_id = models.AutoField(primary_key=True)
    klientas = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="kliento_id",
        related_name="rezervacijos",
        limit_choices_to={"role": "klientas"},
        verbose_name="Klientas",
    )
    treniruote = models.ForeignKey(
        "tvarkarastis.Treniruote",
        on_delete=models.PROTECT,  # DR15: treniruotės su rezervacijų istorija fiziškai šalinti negalima
        db_column="treniruotes_id",
        related_name="rezervacijos",
        verbose_name="Treniruotė",
    )
    busena = models.CharField("Būsena", max_length=30, choices=Busena.choices, default=Busena.AKTYVI)
    sukurta_at = models.DateTimeField("Sukurta", default=timezone.now)
    keista_at = models.DateTimeField("Keista", null=True, blank=True)
    atsaukta_at = models.DateTimeField("Atšaukta", null=True, blank=True)

    class Meta:
        db_table = "rezervacija"
        verbose_name = "rezervacija"
        verbose_name_plural = "rezervacijos"
        ordering = ["-sukurta_at"]
        indexes = [
            models.Index(fields=["treniruote", "busena"], name="rezervacija_treniruote_idx"),
            models.Index(fields=["klientas", "busena"], name="rezervacija_klientas_idx"),
        ]

    def __str__(self):
        return f"{self.klientas.vardas_pavarde} – {self.treniruote} ({self.get_busena_display()})"

class RezervacijosPranesimas(models.Model):
    klientas = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="rezervaciju_pranesimai"
    )
    tekstas = models.TextField()
    sukurta_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "rezervacijos_pranesimas"
        ordering = ["-sukurta_at"]