"""
Lentelės NAUDOTOJAS ir PASKYROS ŽETONAS (ER diagrama, 11 pav.).

Lentelių ir stulpelių pavadinimai sutampa su ER diagrama, tik be lietuviškų raidžių.
"""
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import Q
from django.utils import timezone


class NaudotojasManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, el_pastas, password=None, **laukai):
        if not el_pastas:
            raise ValueError("Būtina nurodyti el. pašto adresą.")
        el_pastas = self.normalize_email(el_pastas).lower()
        naudotojas = self.model(el_pastas=el_pastas, **laukai)
        naudotojas.set_password(password)
        naudotojas.save(using=self._db)
        return naudotojas

    def create_superuser(self, el_pastas, password=None, **laukai):
        laukai.setdefault("role", Naudotojas.Role.ADMINISTRATORIUS)
        laukai.setdefault("paskyros_busena", Naudotojas.Busena.PATVIRTINTA)
        laukai.setdefault("patvirtinta_at", timezone.now())
        return self.create_user(el_pastas, password, **laukai)


class Naudotojas(AbstractBaseUser):
    """Klientų, trenerių ir administratorių paskyros. Teises nusako rolė."""

    class Role(models.TextChoices):
        KLIENTAS = "klientas", "Klientas"
        TRENERIS = "treneris", "Treneris"
        ADMINISTRATORIUS = "administratorius", "Administratorius"

    class Busena(models.TextChoices):
        NEPATVIRTINTA = "nepatvirtinta", "Nepatvirtinta"
        PATVIRTINTA = "patvirtinta", "Patvirtinta"
        DEAKTYVUOTA = "deaktyvuota", "Deaktyvuota"

    naudotojo_id = models.AutoField(primary_key=True)
    el_pastas = models.EmailField("El. paštas", max_length=254, unique=True)
    # Django slaptažodžio laukas saugomas ER diagramos stulpelyje slaptazodzio_maisa
    password = models.CharField("Slaptažodžio maiša", max_length=255, db_column="slaptazodzio_maisa")
    role = models.CharField("Rolė", max_length=30, choices=Role.choices, default=Role.KLIENTAS)
    paskyros_busena = models.CharField(
        "Paskyros būsena", max_length=30, choices=Busena.choices, default=Busena.NEPATVIRTINTA
    )
    vardas = models.CharField("Vardas", max_length=100)
    pavarde = models.CharField("Pavardė", max_length=100)
    telefonas = models.CharField("Telefonas", max_length=30, blank=True)
    gimimo_data = models.DateField("Gimimo data", null=True, blank=True)
    registruota_at = models.DateTimeField("Registruota", default=timezone.now)
    sutikimas_at = models.DateTimeField("Sutikimas su taisyklėmis", null=True, blank=True)
    patvirtinta_at = models.DateTimeField("Paskyra patvirtinta", null=True, blank=True)
    # Django last_login laukas saugomas ER diagramos stulpelyje paskutinis_prisijungimas_at
    last_login = models.DateTimeField(
        "Paskutinis prisijungimas", null=True, blank=True, db_column="paskutinis_prisijungimas_at"
    )
    nesekmingi_bandymai = models.PositiveIntegerField("Nesėkmingi bandymai", default=0)
    blokuota_iki = models.DateTimeField("Blokuota iki", null=True, blank=True)
    profilis_keistas_at = models.DateTimeField("Profilis keistas", null=True, blank=True)
    slaptazodis_keistas_at = models.DateTimeField("Slaptažodis keistas", null=True, blank=True)

    objects = NaudotojasManager()

    USERNAME_FIELD = "el_pastas"
    EMAIL_FIELD = "el_pastas"
    REQUIRED_FIELDS = ["vardas", "pavarde"]

    class Meta:
        db_table = "naudotojas"
        verbose_name = "naudotojas"
        verbose_name_plural = "naudotojai"
        ordering = ["pavarde", "vardas"]
        constraints = [
            models.CheckConstraint(
                condition=Q(role__in=["klientas", "treneris", "administratorius"]),
                name="naudotojas_role_tinkama",
            ),
            models.CheckConstraint(
                condition=Q(paskyros_busena__in=["nepatvirtinta", "patvirtinta", "deaktyvuota"]),
                name="naudotojas_busena_tinkama",
            ),
        ]

    def __str__(self):
        return f"{self.vardas} {self.pavarde} ({self.el_pastas})"

    # --- Patogios savybės kitų žmonių kodui ---------------------------------
    @property
    def vardas_pavarde(self):
        return f"{self.vardas} {self.pavarde}"

    @property
    def yra_klientas(self):
        return self.role == self.Role.KLIENTAS

    @property
    def yra_treneris(self):
        return self.role == self.Role.TRENERIS

    @property
    def yra_administratorius(self):
        return self.role == self.Role.ADMINISTRATORIUS

    @property
    def paskyra_patvirtinta(self):
        """DR2: nepatvirtinta paskyra negali rezervuoti treniruočių ir įsigyti narystės."""
        return self.paskyros_busena == self.Busena.PATVIRTINTA

    def laikinai_uzblokuota(self):
        return self.blokuota_iki is not None and self.blokuota_iki > timezone.now()

    # --- Django reikalaujamos savybės --------------------------------------
    @property
    def is_active(self):
        return self.paskyros_busena != self.Busena.DEAKTYVUOTA

    @property
    def is_staff(self):
        """Į Django administravimo sritį gali patekti tik administratorius."""
        return self.is_active and self.yra_administratorius

    @property
    def is_superuser(self):
        return self.is_staff

    def has_perm(self, perm, obj=None):
        return self.is_staff

    def has_perms(self, perm_list, obj=None):
        return self.is_staff

    def has_module_perms(self, app_label):
        return self.is_staff


class PaskyrosZetonas(models.Model):
    """
    Vienkartiniai el. pašto patvirtinimo, slaptažodžio atkūrimo ir administratoriaus
    prisijungimo kodo žetonai. Saugoma tik žetono maiša, ne pats žetonas.
    """

    class Paskirtis(models.TextChoices):
        EL_PASTO_PATVIRTINIMAS = "el_pasto_patvirtinimas", "El. pašto patvirtinimas"
        SLAPTAZODZIO_ATKURIMAS = "slaptazodzio_atkurimas", "Slaptažodžio atkūrimas"
        ADMIN_2FA = "admin_2fa", "Administratoriaus prisijungimo kodas"

    zetono_id = models.AutoField(primary_key=True)
    naudotojas = models.ForeignKey(
        Naudotojas,
        on_delete=models.CASCADE,
        db_column="naudotojo_id",
        related_name="zetonai",
        verbose_name="Naudotojas",
    )
    paskirtis = models.CharField("Paskirtis", max_length=40, choices=Paskirtis.choices)
    zetono_maisa = models.CharField("Žetono maiša", max_length=255, unique=True)
    galioja_iki = models.DateTimeField("Galioja iki")
    panaudota_at = models.DateTimeField("Panaudota", null=True, blank=True)

    class Meta:
        db_table = "paskyros_zetonas"
        verbose_name = "paskyros žetonas"
        verbose_name_plural = "paskyros žetonai"

    def __str__(self):
        return f"{self.get_paskirtis_display()} – {self.naudotojas.el_pastas}"

    @property
    def galioja(self):
        return self.panaudota_at is None and self.galioja_iki > timezone.now()
