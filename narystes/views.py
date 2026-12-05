from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from bendra.models import VeiksmuZurnalas
from bendra.zurnalas import registruoti_veiksma
from paskyros.decorators import patvirtinta_paskyra_required, role_required
from paskyros.models import Naudotojas

from .forms import NarystesPlanoForma
from .models import Mokejimas, Naryste, NarystesPlanas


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
    narystes = request.user.narystes.select_related("planas")
    mokejimai = Mokejimas.objects.filter(naryste__klientas=request.user).select_related("pasirinktas_planas")
    return render(request, "narystes/mano_naryste.html", {"narystes": narystes, "mokejimai": mokejimai})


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
    if klientas.narystes.filter(
        busena=Naryste.Busena.AKTYVI, galioja_nuo__lte=siandien, galioja_iki__gte=siandien,
    ).exists():
        messages.info(request, "Jau turite galiojančią narystę. Ją galite peržiūrėti skiltyje „Mano narystė“.")
        return redirect("narystes:mano_naryste")

    if klientas.narystes.filter(busena=Naryste.Busena.LAUKIAMA_MOKEJIMO).exists():
        messages.info(request, "Jau turite mokėjimo laukiantį užsakymą.")
        return redirect("narystes:mano_naryste")

    naryste = Naryste.objects.create(klientas=klientas, planas=planas)
    Mokejimas.objects.create(
        naryste=naryste,
        pasirinktas_planas=planas,
        paskirtis=Mokejimas.Paskirtis.ISIGIJIMAS,
        suma=planas.kaina,
        trukme_dienomis_pirkimo_metu=planas.trukme_dienomis,
    )
    messages.success(request, "Užsakymas sukurtas. Laukiama mokėjimo.")
    return redirect("narystes:mano_naryste")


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
