"""Pradiniai kiekvienos rolės langai (DR3: po prisijungimo nukreipiama pagal rolę)."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from paskyros.decorators import role_required
from paskyros.models import Naudotojas


def pradzia(request):
    if not request.user.is_authenticated:
        return redirect("paskyros:prisijungimas")
    if request.user.yra_administratorius:
        return redirect("bendra:administratoriaus_pradzia")
    if request.user.yra_treneris:
        return redirect("bendra:trenerio_pradzia")
    return redirect("bendra:kliento_pradzia")


@role_required(Naudotojas.Role.KLIENTAS)
def kliento_pradzia(request):
    return render(request, "bendra/kliento_pradzia.html")


@role_required(Naudotojas.Role.TRENERIS)
def trenerio_pradzia(request):
    return render(request, "bendra/trenerio_pradzia.html")


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
def administratoriaus_pradzia(request):
    return render(request, "bendra/administratoriaus_pradzia.html")


@login_required
def kuriama(request, pavadinimas, atsakingas):
    """Laikinas langas dalims, kurias programuoja kiti komandos nariai."""
    return render(request, "bendra/kuriama.html", {"pavadinimas": pavadinimas, "atsakingas": atsakingas})
