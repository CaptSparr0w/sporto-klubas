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
    paskelbta_at = models.DateTimeField("Paskelbta", null=True, blank=True)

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


class TvarkarascioUzraktas(models.Model):
    """Vienas migracijoje sukurtas įrašas serializuoja tvarkaraščio pakeitimus.

    Taip apsaugoma ir dar neužimta salė, kai skirtingi treneriai publikuojami
    vienu metu. Rezervacijos toliau užrakina pačią treniruotę.
    """
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)


class LaikoPasiulymas(models.Model):
    class Busena(models.TextChoices):
        LAUKIA = "laukia", "Laukia trenerio atsakymo"
        PATVIRTINTA = "patvirtinta", "Treneris patvirtino"
        ATMESTA = "atmesta", "Treneris atmetė"
        PASKELBTA = "paskelbta", "Paskelbta"
        ATSAUKTA = "atsaukta", "Atšaukta"

    treniruote = models.OneToOneField(Treniruote, on_delete=models.CASCADE, related_name="pasiulymas")
    treneris = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="laiko_pasiulymai", verbose_name="Treneris")
    pavadinimas = models.CharField("Pavadinimas", max_length=150)
    sale = models.CharField("Salė", max_length=100, choices=Treniruote.Sale.choices)
    pradzia = models.DateTimeField("Pradžia")
    trukme_min = models.PositiveIntegerField("Trukmė (min.)")
    vietu_limitas = models.PositiveIntegerField("Vietų limitas")
    versija = models.PositiveIntegerField(default=1)
    busena = models.CharField("Būsena", max_length=30, choices=Busena.choices, default=Busena.LAUKIA)
    atsakymas = models.TextField("Trenerio komentaras", blank=True, max_length=1000)
    atsakyta_at = models.DateTimeField("Atsakyta", null=True, blank=True)
    keista_at = models.DateTimeField("Keista", auto_now=True)

    class Meta:
        ordering = ["pradzia"]
        verbose_name = "laiko pasiūlymas"
        verbose_name_plural = "laiko pasiūlymai"
        constraints = [
            models.CheckConstraint(condition=Q(trukme_min__gt=0), name="pasiulymas_trukme_teigiama"),
            models.CheckConstraint(condition=Q(vietu_limitas__gt=0), name="pasiulymas_limitas_teigiamas"),
        ]

    @property
    def pabaiga(self):
        return self.pradzia + timedelta(minutes=self.trukme_min)

    def __str__(self):
        return f"{self.pavadinimas} (v{self.versija}, {self.get_busena_display()})"


class Lankomumas(models.Model):
    class Zyma(models.TextChoices):
        DALYVAVO = "dalyvavo", "Dalyvavo"
        NEDALYVAVO = "nedalyvavo", "Nedalyvavo"
        NEPAZYMETA = "nepazymeta", "Nepažymėta"

    rezervacija = models.OneToOneField(
        "rezervacijos.Rezervacija", on_delete=models.PROTECT,
        related_name="lankomumas", verbose_name="Rezervacija",
    )
    zyma = models.CharField("Lankomumo žyma", max_length=20, choices=Zyma.choices, default="nepazymeta")
    treneris = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="lankomumo_zymos", verbose_name="Pažymėjęs treneris")
    zymeta_at = models.DateTimeField("Žymėjimo laikas", default=timezone.now)
    versija = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "treniruotes_lankomumas"
        verbose_name = "lankomumo įrašas"
        verbose_name_plural = "lankomumo įrašai"
        constraints = [models.CheckConstraint(
            condition=Q(zyma__in=["dalyvavo", "nedalyvavo", "nepazymeta"]), name="lankomumas_zyma_tinkama",
        )]

    def __str__(self):
        return f"Rezervacija #{self.rezervacija_id}: {self.get_zyma_display()}"
