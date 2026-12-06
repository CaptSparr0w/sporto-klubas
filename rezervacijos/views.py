from datetime import datetime, time

from django.db.models import Count, F, Q
from django.shortcuts import render
from django.utils import timezone

from bendra.views import kuriama
from paskyros.decorators import role_required
from paskyros.models import Naudotojas
from tvarkarastis.models import Treniruote
from .models import Rezervacija
from .forms import TvarkarascioFiltrai

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_http_methods
from narystes.models import Naryste

from .forms import AdminRezervacijosForma
from .forms import PerkelimoForma
from .models import RezervacijosPranesimas


@role_required(Naudotojas.Role.KLIENTAS, Naudotojas.Role.ADMINISTRATORIUS)
def index(request):
    if request.user.yra_administratorius:
        return administratoriaus_rezervacijos(request)

    treniruotes = Treniruote.objects.filter(
        busena=Treniruote.Busena.PASKELBTA,
        pradzia__gte=timezone.now()
    ).select_related("treneris").annotate(
        laisvos_vietos=F("vietu_limitas") - Count(
            "rezervacijos",
            filter=Q(rezervacijos__busena=Rezervacija.Busena.AKTYVI)
        )
    ).order_by("pradzia")

    forma = TvarkarascioFiltrai(request.GET)

    if forma.is_valid():
        filtrai = forma.cleaned_data

        if filtrai["nuo"]:
            nuo = timezone.make_aware(
                datetime.combine(filtrai["nuo"], time.min)
            )
            treniruotes = treniruotes.filter(pradzia__gte=nuo)

        if filtrai["iki"]:
            iki = timezone.make_aware(
                datetime.combine(filtrai["iki"], time.max)
            )
            treniruotes = treniruotes.filter(pradzia__lte=iki)

        if filtrai["pavadinimas"]:
            treniruotes = treniruotes.filter(
                pavadinimas__icontains=filtrai["pavadinimas"]
            )

        if filtrai["treneris"]:
            treniruotes = treniruotes.filter(
                treneris=filtrai["treneris"]
            )

    return render(request, "rezervacijos/tvarkarastis.html", {
        "treniruotes": treniruotes,
        "forma": forma
    })

def rezervavimo_klaida(klientas, treniruote):
    if not klientas.is_active or not klientas.paskyra_patvirtinta:
        return "Paskyra neaktyvi arba nepatvirtinta.", "rezervacijos:index"

    if treniruote.busena != Treniruote.Busena.PASKELBTA:
        return "Treniruotė nėra paskelbta.", "rezervacijos:index"

    if treniruote.pradzia <= timezone.now():
        return "Treniruotė jau prasidėjo.", "rezervacijos:index"

    aktyvios = treniruote.rezervacijos.filter(
        busena=Rezervacija.Busena.AKTYVI
    )

    if aktyvios.filter(klientas=klientas).exists():
        return "Jūs jau rezervavote šią treniruotę.", "rezervacijos:index"

    if aktyvios.count() >= treniruote.vietu_limitas:
        return "Laisvų vietų nebeliko. Pasirinkite kitą treniruotę.", "rezervacijos:index"

    treniruotes_data = timezone.localdate(treniruote.pradzia)

    if not klientas.narystes.filter(
        busena=Naryste.Busena.AKTYVI,
        galioja_nuo__lte=treniruotes_data,
        galioja_iki__gte=treniruotes_data
    ).exists():
        return "Narystė treniruotės dieną negalios. Įsigykite arba pratęskite narystę.", "narystes:index"

    return None


@role_required(Naudotojas.Role.KLIENTAS)
@require_http_methods(["GET", "POST"])
def rezervuoti(request, treniruotes_id):
    if request.method == "POST":
        with transaction.atomic():
            klientas = Naudotojas.objects.select_for_update().get(
                pk=request.user.pk
            )
            treniruote = get_object_or_404(
                Treniruote.objects.select_for_update(),
                pk=treniruotes_id
            )

            klaida = rezervavimo_klaida(klientas, treniruote)

            if klaida is None:
                Rezervacija.objects.create(
                    klientas=klientas,
                    treniruote=treniruote
                )

        if klaida:
            messages.error(request, klaida[0])
            return redirect(klaida[1])

        messages.success(request, "Treniruotė sėkmingai rezervuota.")
        return redirect("rezervacijos:index")

    treniruote = get_object_or_404(Treniruote, pk=treniruotes_id)
    klaida = rezervavimo_klaida(request.user, treniruote)

    if klaida:
        messages.error(request, klaida[0])
        return redirect(klaida[1])

    return render(request, "rezervacijos/patvirtinimas.html", {
        "treniruote": treniruote
    })
@role_required(Naudotojas.Role.KLIENTAS)
def mano_rezervacijos(request):
    rezervacijos = Rezervacija.objects.filter(
        klientas=request.user
    ).select_related(
        "treniruote__treneris"
    ).order_by("-treniruote__pradzia")

    forma = TvarkarascioFiltrai(request.GET)

    if forma.is_valid():
        filtrai = forma.cleaned_data

        if filtrai["nuo"]:
            rezervacijos = rezervacijos.filter(
                treniruote__pradzia__gte=timezone.make_aware(
                    datetime.combine(filtrai["nuo"], time.min)
                )
            )

        if filtrai["iki"]:
            rezervacijos = rezervacijos.filter(
                treniruote__pradzia__lte=timezone.make_aware(
                    datetime.combine(filtrai["iki"], time.max)
                )
            )

        if filtrai["pavadinimas"]:
            rezervacijos = rezervacijos.filter(
                treniruote__pavadinimas__icontains=filtrai["pavadinimas"]
            )

        if filtrai["treneris"]:
            rezervacijos = rezervacijos.filter(
                treniruote__treneris=filtrai["treneris"]
            )

    return render(request, "rezervacijos/mano_rezervacijos.html", {
        "rezervacijos": rezervacijos,
        "forma": forma,
        "dabar": timezone.now(),
        "pranesimai": request.user.rezervaciju_pranesimai.all()
    })


@role_required(Naudotojas.Role.KLIENTAS, Naudotojas.Role.ADMINISTRATORIUS)
@require_http_methods(["POST"])
def atsaukti(request, rezervacijos_id):
    administratorius = request.user.yra_administratorius
    kur = "rezervacijos:index" if administratorius else "rezervacijos:mano_rezervacijos"

    with transaction.atomic():
        rezervacijos = Rezervacija.objects.all()

        if not administratorius:
            rezervacijos = rezervacijos.filter(klientas=request.user)

        rezervacija = get_object_or_404(
            rezervacijos, pk=rezervacijos_id
        )

        Naudotojas.objects.select_for_update().get(
            pk=rezervacija.klientas_id
        )

        treniruote = Treniruote.objects.select_for_update().get(
            pk=rezervacija.treniruote_id
        )

        rezervacija = rezervacijos.select_for_update().get(
            pk=rezervacijos_id
        )

        if rezervacija.busena != Rezervacija.Busena.AKTYVI:
            messages.error(request, "Rezervacija jau atšaukta.")
            return redirect(kur)

        if treniruote.pradzia <= timezone.now():
            messages.error(request, "Treniruotė jau prasidėjo.")
            return redirect(kur)

        atsaukti_rezervacija(rezervacija)

        if administratorius:
            RezervacijosPranesimas.objects.create(
                klientas_id=rezervacija.klientas_id,
                tekstas=f"Administratorius atšaukė Jūsų rezervaciją: {treniruote}."
            )

    messages.success(request, "Rezervacija sėkmingai atšaukta.")
    return redirect(kur)


def atsaukti_rezervacija(rezervacija):
    rezervacija.busena = Rezervacija.Busena.ATSAUKTA
    rezervacija.atsaukta_at = timezone.now()
    rezervacija.keista_at = rezervacija.atsaukta_at
    rezervacija.save(update_fields=["busena", "atsaukta_at", "keista_at"])


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
def administratoriaus_rezervacijos(request):
    rezervacijos = Rezervacija.objects.select_related(
        "klientas", "treniruote__treneris"
    ).order_by("-treniruote__pradzia")

    forma = TvarkarascioFiltrai(request.GET)

    if forma.is_valid():
        filtrai = forma.cleaned_data

        if filtrai["nuo"]:
            rezervacijos = rezervacijos.filter(
                treniruote__pradzia__gte=timezone.make_aware(
                    datetime.combine(filtrai["nuo"], time.min)
                )
            )

        if filtrai["iki"]:
            rezervacijos = rezervacijos.filter(
                treniruote__pradzia__lte=timezone.make_aware(
                    datetime.combine(filtrai["iki"], time.max)
                )
            )

        if filtrai["pavadinimas"]:
            rezervacijos = rezervacijos.filter(
                treniruote__pavadinimas__icontains=filtrai["pavadinimas"]
            )

        if filtrai["treneris"]:
            rezervacijos = rezervacijos.filter(
                treniruote__treneris=filtrai["treneris"]
            )

    return render(request, "rezervacijos/admin_rezervacijos.html", {
        "rezervacijos": rezervacijos,
        "forma": forma,
        "dabar": timezone.now()
    })

@role_required(Naudotojas.Role.ADMINISTRATORIUS)
@require_http_methods(["GET", "POST"])
def admin_sukurti(request):
    forma = AdminRezervacijosForma(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and forma.is_valid():
        with transaction.atomic():
            klientas = get_object_or_404(
                Naudotojas.objects.select_for_update(),
                pk=forma.cleaned_data["klientas"].pk,
                role=Naudotojas.Role.KLIENTAS
            )

            treniruote = get_object_or_404(
                Treniruote.objects.select_for_update(),
                pk=forma.cleaned_data["treniruote"].pk
            )

            klaida = rezervavimo_klaida(klientas, treniruote)

            if klaida is None:
                Rezervacija.objects.create(
                    klientas=klientas,
                    treniruote=treniruote
                )

        if klaida is None:
            messages.success(request, "Kliento rezervacija sėkmingai sukurta.")
            return redirect("rezervacijos:index")
            RezervacijosPranesimas.objects.create(
                klientas=klientas,
                tekstas=f"Administratorius sukūrė Jums rezervaciją: {treniruote}."
            )

        forma.add_error(None, klaida[0])

    return render(request, "rezervacijos/admin_sukurti.html", {
        "forma": forma
    })


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
@require_http_methods(["GET", "POST"])
def admin_perkelti(request, rezervacijos_id):
    rezervacija = get_object_or_404(Rezervacija, pk=rezervacijos_id)

    if rezervacija.busena != Rezervacija.Busena.AKTYVI or rezervacija.treniruote.pradzia <= timezone.now():
        messages.error(request, "Šios rezervacijos perkelti negalima.")
        return redirect("rezervacijos:index")

    forma = PerkelimoForma(
        request.POST if request.method == "POST" else None,
        treniruote_id=rezervacija.treniruote_id
    )

    if request.method == "POST" and forma.is_valid():
        with transaction.atomic():
            klientas = Naudotojas.objects.select_for_update().get(
                pk=rezervacija.klientas_id
            )

            naujos_id = forma.cleaned_data["treniruote"].pk

            treniruotes = {
                t.pk: t for t in Treniruote.objects.select_for_update().filter(
                    pk__in=[rezervacija.treniruote_id, naujos_id]
                ).order_by("pk")
            }

            rezervacija = Rezervacija.objects.select_for_update().get(
                pk=rezervacijos_id
            )

            sena = treniruotes[rezervacija.treniruote_id]
            nauja = treniruotes.get(naujos_id)

            if rezervacija.busena != Rezervacija.Busena.AKTYVI or sena.pradzia <= timezone.now():
                messages.error(request, "Šios rezervacijos perkelti negalima.")
                return redirect("rezervacijos:index")

            if nauja is None:
                forma.add_error("treniruote", "Pasirinkta treniruotė nebeprieinama.")
            else:
                klaida = rezervavimo_klaida(klientas, nauja)

                if klaida:
                    forma.add_error(None, klaida[0])
                else:
                    atsaukti_rezervacija(rezervacija)

                    Rezervacija.objects.create(
                        klientas=klientas,
                        treniruote=nauja
                    )

        if not forma.errors:
            messages.success(request, "Rezervacija sėkmingai perkelta.")
            return redirect("rezervacijos:index")

        RezervacijosPranesimas.objects.create(
            klientas=klientas,
            tekstas=f"Administratorius perkėlė Jūsų rezervaciją iš {sena} į {nauja}."
        )

    return render(request, "rezervacijos/admin_perkelti.html", {
        "rezervacija": rezervacija,
        "forma": forma
    })