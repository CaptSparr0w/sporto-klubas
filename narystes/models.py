"""
Lentelės NARYSTĖS PLANAS, NARYSTĖ ir MOKĖJIMAS (ER diagrama, 11 pav.).

Lenteles sukūrė 1 žmogus, o narystės ir mokėjimų funkcionalumą (DR6–DR12)
programuoja 2 žmogus.
"""
from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class NarystesPlanas(models.Model):
    class Busena(models.TextChoices):
        AKTYVUS = "aktyvus", "Aktyvus"
        NEAKTYVUS = "neaktyvus", "Neaktyvus"

    plano_id = models.AutoField(primary_key=True)
    pavadinimas = models.CharField("Pavadinimas", max_length=100)
    aprasymas = models.TextField("Aprašymas", blank=True)
    trukme_dienomis = models.PositiveIntegerField("Trukmė (d.)")
    kaina = models.DecimalField("Kaina (EUR)", max_digits=10, decimal_places=2)
    busena = models.CharField("Būsena", max_length=30, choices=Busena.choices, default=Busena.AKTYVUS)
    keista_at = models.DateTimeField("Keista", null=True, blank=True, auto_now=True)

    class Meta:
        db_table = "narystes_planas"
        verbose_name = "narystės planas"
        verbose_name_plural = "narystės planai"
        ordering = ["trukme_dienomis"]
        constraints = [
            models.CheckConstraint(condition=Q(trukme_dienomis__gt=0), name="planas_trukme_teigiama"),
            models.CheckConstraint(condition=Q(kaina__gte=0), name="planas_kaina_neneigiama"),
        ]

    def __str__(self):
        return f"{self.pavadinimas} ({self.trukme_dienomis} d., {self.kaina} EUR)"


class Naryste(models.Model):
    class Busena(models.TextChoices):
        LAUKIAMA_MOKEJIMO = "laukiama_mokejimo", "Laukiama mokėjimo"
        AKTYVI = "aktyvi", "Aktyvi"
        PASIBAIGUSI = "pasibaigusi", "Pasibaigusi"

    narystes_id = models.AutoField(primary_key=True)
    klientas = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="kliento_id",
        related_name="narystes",
        limit_choices_to={"role": "klientas"},
        verbose_name="Klientas",
    )
    planas = models.ForeignKey(
        NarystesPlanas,
        on_delete=models.PROTECT,  # DR7: plano su narystėmis ištrinti negalima
        db_column="plano_id",
        related_name="narystes",
        verbose_name="Planas",
    )
    busena = models.CharField(
        "Būsena", max_length=30, choices=Busena.choices, default=Busena.LAUKIAMA_MOKEJIMO
    )
    sukurta_at = models.DateTimeField("Sukurta", default=timezone.now)
    galioja_nuo = models.DateField("Galioja nuo", null=True, blank=True)
    galioja_iki = models.DateField("Galioja iki", null=True, blank=True)
    priminimas_issiustas_at = models.DateTimeField("Priminimas išsiųstas", null=True, blank=True)

    class Meta:
        db_table = "naryste"
        verbose_name = "narystė"
        verbose_name_plural = "narystės"
        ordering = ["-sukurta_at"]
        indexes = [models.Index(fields=["klientas", "busena"], name="naryste_klientas_busena_idx")]
        constraints = [
            models.CheckConstraint(
                condition=Q(galioja_nuo__isnull=True)
                | Q(galioja_iki__isnull=True)
                | Q(galioja_iki__gte=F("galioja_nuo")),
                name="naryste_datos_tinkamos",
            ),
        ]

    def __str__(self):
        return f"{self.klientas} – {self.planas.pavadinimas} ({self.get_busena_display()})"


class Mokejimas(models.Model):
    class Paskirtis(models.TextChoices):
        ISIGIJIMAS = "isigijimas", "Įsigijimas"
        PRATESIMAS = "pratesimas", "Pratęsimas"

    class Busena(models.TextChoices):
        INICIJUOTAS = "inicijuotas", "Inicijuotas"
        SEKMINGAS = "sekmingas", "Sėkmingas"
        NESEKMINGAS = "nesekmingas", "Nesėkmingas"

    mokejimo_id = models.AutoField(primary_key=True)
    naryste = models.ForeignKey(
        Naryste,
        on_delete=models.PROTECT,
        db_column="narystes_id",
        related_name="mokejimai",
        verbose_name="Narystė",
    )
    pasirinktas_planas = models.ForeignKey(
        NarystesPlanas,
        on_delete=models.PROTECT,
        db_column="pasirinkto_plano_id",
        related_name="mokejimai",
        verbose_name="Pasirinktas planas",
    )
    # NR27: tas pats teikėjo pranešimas apdorojamas tik vieną kartą
    teikejo_operacijos_id = models.CharField(
        "Teikėjo operacijos ID", max_length=150, unique=True, null=True, blank=True
    )
    paskirtis = models.CharField("Paskirtis", max_length=30, choices=Paskirtis.choices)
    busena = models.CharField("Būsena", max_length=30, choices=Busena.choices, default=Busena.INICIJUOTAS)
    suma = models.DecimalField("Suma", max_digits=10, decimal_places=2)
    valiuta = models.CharField("Valiuta", max_length=3, default="EUR")
    trukme_dienomis_pirkimo_metu = models.PositiveIntegerField("Plano trukmė pirkimo metu (d.)")
    inicijuota_at = models.DateTimeField("Inicijuota", default=timezone.now)
    patvirtinta_at = models.DateTimeField("Patvirtinta", null=True, blank=True)

    class Meta:
        db_table = "mokejimas"
        verbose_name = "mokėjimas"
        verbose_name_plural = "mokėjimai"
        ordering = ["-inicijuota_at"]
        constraints = [
            models.CheckConstraint(condition=Q(suma__gte=0), name="mokejimas_suma_neneigiama"),
        ]

    def __str__(self):
        return f"Mokėjimas #{self.mokejimo_id}: {self.suma} {self.valiuta} ({self.get_busena_display()})"
