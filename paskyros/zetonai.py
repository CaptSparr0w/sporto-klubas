"""
Vienkartinių žetonų kūrimas ir tikrinimas (DR2, DR4, NR29).

Nuorodų žetonai: atsitiktinė 43 simbolių eilutė siunčiama el. paštu, o duomenų
bazėje saugoma tik jos SHA-256 maiša. Pavogus duomenų bazę, nuorodų atkurti nepavyks.

Administratoriaus kodas: 6 skaitmenų kodas, saugomas slaptažodžio maiša su druska.
"""
import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from .models import PaskyrosZetonas


def _maisa(zetonas):
    return hashlib.sha256(zetonas.encode("utf-8")).hexdigest()


def _anuliuoti_ankstesnius(naudotojas, paskirtis):
    """Naujas žetonas panaikina ankstesnius tos pačios paskirties žetonus."""
    PaskyrosZetonas.objects.filter(
        naudotojas=naudotojas, paskirtis=paskirtis, panaudota_at__isnull=True
    ).update(panaudota_at=timezone.now())


def sukurti_nuorodos_zetona(naudotojas, paskirtis, galiojimas: timedelta) -> str:
    _anuliuoti_ankstesnius(naudotojas, paskirtis)
    zetonas = secrets.token_urlsafe(32)
    PaskyrosZetonas.objects.create(
        naudotojas=naudotojas,
        paskirtis=paskirtis,
        zetono_maisa=_maisa(zetonas),
        galioja_iki=timezone.now() + galiojimas,
    )
    return zetonas


def rasti_galiojanti_zetona(zetonas, paskirtis):
    """Grąžina galiojantį ir dar nepanaudotą žetoną arba None."""
    return (
        PaskyrosZetonas.objects.select_related("naudotojas")
        .filter(
            zetono_maisa=_maisa(zetonas),
            paskirtis=paskirtis,
            panaudota_at__isnull=True,
            galioja_iki__gt=timezone.now(),
        )
        .first()
    )


def pazymeti_panaudota(zetono_irasas):
    zetono_irasas.panaudota_at = timezone.now()
    zetono_irasas.save(update_fields=["panaudota_at"])


def sukurti_admin_koda(naudotojas, galiojimas: timedelta) -> str:
    paskirtis = PaskyrosZetonas.Paskirtis.ADMIN_2FA
    _anuliuoti_ankstesnius(naudotojas, paskirtis)
    kodas = f"{secrets.randbelow(1_000_000):06d}"
    PaskyrosZetonas.objects.create(
        naudotojas=naudotojas,
        paskirtis=paskirtis,
        zetono_maisa=make_password(kodas),
        galioja_iki=timezone.now() + galiojimas,
    )
    return kodas


def patikrinti_admin_koda(naudotojas, kodas) -> bool:
    irasas = (
        PaskyrosZetonas.objects.filter(
            naudotojas=naudotojas,
            paskirtis=PaskyrosZetonas.Paskirtis.ADMIN_2FA,
            panaudota_at__isnull=True,
            galioja_iki__gt=timezone.now(),
        )
        .order_by("-zetono_id")
        .first()
    )
    if irasas and check_password(kodas, irasas.zetono_maisa):
        pazymeti_panaudota(irasas)
        return True
    return False
