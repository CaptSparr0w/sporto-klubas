"""
Lentelės TRENIRUOTĖ ir TRENERIO GALIMAS LAIKAS (ER diagrama, 11 pav.).

Lenteles sukūrė 1 žmogus, o tvarkaraščio valdymą (DR13–DR15, DR23–DR24)
programuoja 4 žmogus.
"""
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class TrenerioGalimasLaikas(models.Model):
    laiko_id = models.AutoField(primary_key=True)
    treneris = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_column="trenerio_id",
        related_name="galimi_laikai",
        limit_choices_to={"role": "treneris"},
        verbose_name="Treneris",
    )
    pradzia = models.DateTimeField("Pradžia")
    pabaiga = models.DateTimeField("Pabaiga")

    class Meta:
        db_table = "trenerio_galimas_laikas"
        verbose_name = "trenerio galimas laikas"
        verbose_name_plural = "trenerių galimi laikai"
        ordering = ["pradzia"]
        constraints = [
            models.CheckConstraint(condition=Q(pabaiga__gt=F("pradzia")), name="galimas_laikas_pabaiga_po_pradzios"),
        ]

    def __str__(self):
        pradzia, pabaiga = timezone.localtime(self.pradzia), timezone.localtime(self.pabaiga)
        return f"{self.treneris.vardas_pavarde}: {pradzia:%Y-%m-%d %H:%M}–{pabaiga:%H:%M}"


class Treniruote(models.Model):
    class Sale(models.TextChoices):
        DIDZIOJI = "didzioji", "Didžioji salė"
        MAZOJI = "mazoji", "Mažoji salė"
        TRENIRUOKLIU = "treniruokliu", "Treniruoklių salė"
        JOGOS = "jogos", "Jogos salė"

    class Busena(models.TextChoices):
        JUODRASTIS = "juodrastis", "Juodraštis"
        PASKELBTA = "paskelbta", "Paskelbta"
        ATSAUKTA = "atsaukta", "Atšaukta"

    treniruotes_id = models.AutoField(primary_key=True)
    treneris = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="trenerio_id",
        related_name="vedamos_treniruotes",
        limit_choices_to={"role": "treneris"},
        verbose_name="Treneris",
    )
    pavadinimas = models.CharField("Pavadinimas", max_length=150)
    sale = models.CharField("Salė", max_length=100, choices=Sale.choices)
    pradzia = models.DateTimeField("Pradžia")
    trukme_min = models.PositiveIntegerField("Trukmė (min.)")
    vietu_limitas = models.PositiveIntegerField("Vietų limitas")
    busena = models.CharField("Būsena", max_length=30, choices=Busena.choices, default=Busena.JUODRASTIS)
    sukurta_at = models.DateTimeField("Sukurta", default=timezone.now)
    keista_at = models.DateTimeField("Keista", null=True, blank=True, auto_now=True)

    class Meta:
        db_table = "treniruote"
        verbose_name = "treniruotė"
        verbose_name_plural = "treniruotės"
        ordering = ["pradzia"]
        indexes = [
            models.Index(fields=["pradzia"], name="treniruote_pradzia_idx"),
            models.Index(fields=["treneris", "pradzia"], name="treniruote_treneris_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(trukme_min__gt=0), name="treniruote_trukme_teigiama"),
            models.CheckConstraint(condition=Q(vietu_limitas__gt=0), name="treniruote_limitas_teigiamas"),
        ]

    def __str__(self):
        return f"{self.pavadinimas} {timezone.localtime(self.pradzia):%Y-%m-%d %H:%M}"

    @property
    def pabaiga(self):
        return self.pradzia + timedelta(minutes=self.trukme_min)
