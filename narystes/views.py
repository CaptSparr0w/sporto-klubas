from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from bendra.models import VeiksmuZurnalas
from bendra.zurnalas import registruoti_veiksma
from paskyros.decorators import role_required
from paskyros.models import Naudotojas

from .forms import NarystesPlanoForma
from .models import NarystesPlanas


@role_required(Naudotojas.Role.KLIENTAS, Naudotojas.Role.ADMINISTRATORIUS)
@require_safe
def index(request):
    planai = NarystesPlanas.objects.all()
    if request.user.yra_administratorius:
        return render(request, "narystes/planu_valdymas.html", {"planai": planai})

    aktyvus_planai = planai.filter(busena=NarystesPlanas.Busena.AKTYVUS)
    return render(request, "narystes/planai.html", {"planai": aktyvus_planai})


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
