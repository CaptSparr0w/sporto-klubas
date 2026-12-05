from django.contrib import messages
from django.db import transaction
from django.db.models import Exists, OuterRef, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from bendra.models import VeiksmuZurnalas
from bendra.zurnalas import registruoti_veiksma
from paskyros.decorators import patvirtinta_paskyra_required, role_required
from paskyros.models import Naudotojas

from .forms import NarystesPlanoForma
from .models import Mokejimas, Naryste, NarystesPlanas
from .mokejimai import MokejimoRezultatoKlaida, apdoroti_mokejimo_rezultata


def _galiojancios_narystes(klientas, data):
    return klientas.narystes.filter(
        busena=Naryste.Busena.AKTYVI, galioja_nuo__lte=data, galioja_iki__gte=data,
    )


def _laukiantys_mokejimai(klientas):
    return Mokejimas.objects.filter(naryste__klientas=klientas, busena=Mokejimas.Busena.INICIJUOTAS)


@role_required(Naudotojas.Role.KLIENTAS, Naudotojas.Role.ADMINISTRATORIUS)
@require_safe
def index(request):
    planai = NarystesPlanas.objects.all()
    if request.user.yra_administratorius:
        return render(request, "narystes/planu_valdymas.html", {"planai": planai})

    aktyvus_planai = planai.filter(busena=NarystesPlanas.Busena.AKTYVUS)
    return render(request, "narystes/planai.html", {"planai": aktyvus_planai})


@role_required(Naudotojas.Role.KLIENTAS)
@require_safe
def mano_naryste(request):
    bandymai = Mokejimas.objects.filter(naryste_id=OuterRef("pk"))
    paskutinis = bandymai.order_by("-inicijuota_at", "-pk")
    narystes = request.user.narystes.select_related("planas").annotate(
        laukia_rezultato=Exists(bandymai.filter(busena=Mokejimas.Busena.INICIJUOTAS)),
        paskutinio_mokejimo_busena=Subquery(paskutinis.values("busena")[:1]),
    )
    mokejimai = Mokejimas.objects.filter(naryste__klientas=request.user).select_related("pasirinktas_planas")
    return render(request, "narystes/mano_naryste.html", {"narystes": narystes, "mokejimai": mokejimai})


@role_required(Naudotojas.Role.KLIENTAS)
@patvirtinta_paskyra_required
@require_POST
@transaction.atomic
def pakartoti_mokejima(request, pk):
    klientas = Naudotojas.objects.select_for_update().get(pk=request.user.pk)
    naryste = get_object_or_404(klientas.narystes.select_for_update(), pk=pk)
    if _laukiantys_mokejimai(klientas).exists():
        messages.info(request, "Ankstesnis mokėjimas dar laukia rezultato.")
        return redirect("narystes:mano_naryste")

    ankstesnis = naryste.mokejimai.order_by("-inicijuota_at", "-pk").first()
    if ankstesnis is None or ankstesnis.busena != Mokejimas.Busena.NESEKMINGAS:
        messages.info(request, "Pakartoti galima tik nesėkmingą mokėjimą.")
        return redirect("narystes:mano_naryste")
    if ankstesnis.paskirtis == Mokejimas.Paskirtis.PRATESIMAS:
        return redirect("narystes:narystes_pratesimas", pk=naryste.pk)
    if _galiojancios_narystes(klientas, timezone.localdate()).exists():
        messages.info(request, "Jau turite galiojančią narystę.")
        return redirect("narystes:mano_naryste")
    mokejimas = Mokejimas.objects.create(
        naryste=naryste,
        pasirinktas_planas_id=ankstesnis.pasirinktas_planas_id,
        paskirtis=ankstesnis.paskirtis,
        suma=ankstesnis.suma,
        valiuta=ankstesnis.valiuta,
        trukme_dienomis_pirkimo_metu=ankstesnis.trukme_dienomis_pirkimo_metu,
    )
    messages.success(request, "Sukurtas naujas mokėjimo bandymas.")
    return redirect("narystes:mokejimo_imitacija", pk=mokejimas.pk)


@role_required(Naudotojas.Role.KLIENTAS)
@patvirtinta_paskyra_required
@require_http_methods(["GET", "HEAD", "POST"])
def mokejimo_imitacija(request, pk):
    mokejimas = get_object_or_404(
        Mokejimas.objects.select_related("pasirinktas_planas"),
        pk=pk, naryste__klientas=request.user,
    )
    if request.method == "POST":
        busena = request.POST.get("busena")
        try:
            if busena == Mokejimas.Busena.INICIJUOTAS and mokejimas.busena == Mokejimas.Busena.INICIJUOTAS:
                messages.info(request, "Mokėjimas laukia patvirtinimo.")
            else:
                rezultatas = apdoroti_mokejimo_rezultata(
                    mokejimas.pk, f"imitacija-{mokejimas.pk}", mokejimas.suma, mokejimas.valiuta, busena,
                )
                if rezultatas.busena == Mokejimas.Busena.SEKMINGAS:
                    if rezultatas.paskirtis == Mokejimas.Paskirtis.PRATESIMAS:
                        messages.success(request, "Imituotas mokėjimas sėkmingas. Narystė pratęsta.")
                    else:
                        messages.success(request, "Imituotas mokėjimas sėkmingas. Narystė aktyvuota.")
                else:
                    messages.warning(request, "Imituotas mokėjimas nepavyko. Galite bandyti dar kartą.")
        except MokejimoRezultatoKlaida as klaida:
            messages.error(request, str(klaida))
        return redirect("narystes:mano_naryste")

    return render(request, "narystes/mokejimo_imitacija.html", {"mokejimas": mokejimas})


@role_required(Naudotojas.Role.KLIENTAS)
@patvirtinta_paskyra_required
@require_http_methods(["GET", "HEAD", "POST"])
@transaction.atomic
def plano_isigijimas(request, pk):
    planai = NarystesPlanas.objects.filter(busena=NarystesPlanas.Busena.AKTYVUS)
    if request.method == "POST":
        klientas = Naudotojas.objects.select_for_update().get(pk=request.user.pk)
        if not klientas.is_active or not klientas.paskyra_patvirtinta:
            messages.error(request, "Narystę gali įsigyti tik aktyvi ir patvirtinta kliento paskyra.")
            return redirect("narystes:index")
        planai = planai.select_for_update()

    planas = get_object_or_404(planai, pk=pk)
    if request.method != "POST":
        return render(request, "narystes/isigijimas.html", {"planas": planas})

    if (
        request.POST.get("kaina") != str(planas.kaina)
        or request.POST.get("trukme_dienomis") != str(planas.trukme_dienomis)
    ):
        messages.warning(request, "Pasikeitė plano kaina arba trukmė. Peržiūrėkite ir patvirtinkite sąlygas.")
        return render(request, "narystes/isigijimas.html", {"planas": planas})

    siandien = timezone.localdate()
    if _galiojancios_narystes(klientas, siandien).exists():
        messages.info(request, "Jau turite galiojančią narystę. Ją galite pratęsti skiltyje „Mano narystė“.")
        return redirect("narystes:mano_naryste")

    if _laukiantys_mokejimai(klientas).exists() or klientas.narystes.filter(busena=Naryste.Busena.LAUKIAMA_MOKEJIMO).exists():
        messages.info(request, "Jau turite mokėjimo laukiantį užsakymą.")
        return redirect("narystes:mano_naryste")

    naryste = Naryste.objects.create(klientas=klientas, planas=planas)
    mokejimas = Mokejimas.objects.create(
        naryste=naryste,
        pasirinktas_planas=planas,
        paskirtis=Mokejimas.Paskirtis.ISIGIJIMAS,
        suma=planas.kaina,
        trukme_dienomis_pirkimo_metu=planas.trukme_dienomis,
    )
    messages.success(request, "Užsakymas sukurtas. Laukiama mokėjimo.")
    return redirect("narystes:mokejimo_imitacija", pk=mokejimas.pk)


@role_required(Naudotojas.Role.KLIENTAS)
@patvirtinta_paskyra_required
@require_http_methods(["GET", "HEAD", "POST"])
@transaction.atomic
def narystes_pratesimas(request, pk, plano_id=None):
    klientas = request.user
    narystes = klientas.narystes.all()
    planai = NarystesPlanas.objects.filter(busena=NarystesPlanas.Busena.AKTYVUS)
    if request.method == "POST":
        klientas = Naudotojas.objects.select_for_update().get(pk=klientas.pk)
        narystes = klientas.narystes.select_for_update()
        planai = planai.select_for_update()

    naryste = get_object_or_404(
        narystes.exclude(busena=Naryste.Busena.LAUKIAMA_MOKEJIMO), pk=pk,
    )
    galiojancios = _galiojancios_narystes(klientas, timezone.localdate())
    if galiojancios.exclude(pk=pk).exists() or _laukiantys_mokejimai(klientas).exists():
        messages.info(request, "Pratęskite galiojančią narystę arba užbaikite pradėtą mokėjimą.")
        return redirect("narystes:mano_naryste")
    if galiojancios.filter(pk=pk).exists():
        planai = planai.filter(pk=naryste.planas_id)
    if plano_id is None:
        return render(request, "narystes/pratesimo_planai.html", {"naryste": naryste, "planai": planai})

    planas = get_object_or_404(planai, pk=plano_id)
    kontekstas = {"planas": planas, "pratesimas": True}
    if request.method != "POST":
        return render(request, "narystes/isigijimas.html", kontekstas)
    if not klientas.paskyra_patvirtinta:
        return redirect("narystes:mano_naryste")
    if (
        request.POST.get("kaina") != str(planas.kaina)
        or request.POST.get("trukme_dienomis") != str(planas.trukme_dienomis)
    ):
        messages.warning(request, "Pasikeitė plano kaina arba trukmė. Peržiūrėkite ir patvirtinkite sąlygas.")
        return render(request, "narystes/isigijimas.html", kontekstas)

    mokejimas = Mokejimas.objects.create(
        naryste=naryste, pasirinktas_planas=planas, paskirtis=Mokejimas.Paskirtis.PRATESIMAS,
        suma=planas.kaina, trukme_dienomis_pirkimo_metu=planas.trukme_dienomis,
    )
    return redirect("narystes:mokejimo_imitacija", pk=mokejimas.pk)


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
@require_http_methods(["GET", "HEAD", "POST"])
@transaction.atomic
def plano_forma(request, pk=None):
    planas = None
    if pk is not None:
        planai = NarystesPlanas.objects.all()
        if request.method == "POST":
            planai = planai.select_for_update()
        planas = get_object_or_404(planai, pk=pk)

    duomenys = request.POST if request.method == "POST" else None
    forma = NarystesPlanoForma(duomenys, instance=planas)
    if forma.is_valid():
        if planas is None or forma.has_changed():
            issaugotas_planas = forma.save()
            veiksmas = (
                VeiksmuZurnalas.Veiksmas.SUKURTA
                if planas is None
                else VeiksmuZurnalas.Veiksmas.PAKEISTA
            )
            registruoti_veiksma(request.user, veiksmas, issaugotas_planas)
            messages.success(request, "Narystės planas išsaugotas.")
        return redirect("narystes:index")

    return render(request, "narystes/plano_forma.html", {"forma": forma, "planas": planas})


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
@require_POST
@transaction.atomic
def plana_deaktyvuoti(request, pk):
    planas = get_object_or_404(NarystesPlanas.objects.select_for_update(), pk=pk)
    if planas.busena == NarystesPlanas.Busena.AKTYVUS:
        planas.busena = NarystesPlanas.Busena.NEAKTYVUS
        planas.save(update_fields=["busena", "keista_at"])
        registruoti_veiksma(request.user, VeiksmuZurnalas.Veiksmas.PAKEISTA, planas)
        messages.success(request, "Narystės planas deaktyvuotas.")
    return redirect("narystes:index")
