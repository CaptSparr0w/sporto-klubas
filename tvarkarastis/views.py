from datetime import datetime, time, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, Q, When
from django.core.paginator import Paginator
from django.http import QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from bendra.models import VeiksmuZurnalas
from bendra.zurnalas import registruoti_veiksma
from paskyros.decorators import role_required
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija
from . import services
from .ataskaitos import eksportuoti_csv, sudaryti_ataskaita
from .forms import AtaskaitosForma, AtsakymoForma, LaikoForma, LankomumoFormos, TreniruotesForma, TvarkarascioForma, VeiksmoForma
from .models import LaikoPasiulymas, TrenerioGalimasLaikas, Treniruote

STAFAS = (Naudotojas.Role.TRENERIS, Naudotojas.Role.ADMINISTRATORIUS)


def filtruoti(qs, d, laukas="pradzia"):
    if d.get("nuo"):
        qs = qs.filter(**{laukas + "__gte": timezone.make_aware(datetime.combine(d["nuo"], time.min))})
    if d.get("iki"):
        qs = qs.filter(**{laukas + "__lte": timezone.make_aware(datetime.combine(d["iki"], time.max))})
    return qs


def klaidos(forma, exc):
    for tekstas in exc.messages:
        forma.add_error(None, tekstas)


@role_required(*STAFAS)
@require_http_methods(["GET"])
def index(request):
    forma = TvarkarascioForma(request.GET)
    qs = Treniruote.objects.select_related("treneris", "pasiulymas__treneris")
    if request.user.yra_treneris:
        qs = qs.filter(treneris=request.user, busena=Treniruote.Busena.PASKELBTA)
        forma.fields.pop("treneris")
        forma.fields.pop("busena")
    if forma.is_valid():
        d = forma.cleaned_data
        qs = filtruoti(qs, d)
        if d.get("pavadinimas"):
            qs = qs.filter(pavadinimas__icontains=d["pavadinimas"])
        if d.get("treneris"):
            qs = qs.filter(treneris=d["treneris"])
        if d.get("busena"):
            if d["busena"] in ("laukia", "patvirtinta", "atmesta"):
                qs = qs.filter(pasiulymas__busena=d["busena"])
            else:
                qs = qs.filter(busena=d["busena"])
    else:
        qs = qs.none()
    qs = qs.annotate(dalyviu_skaicius=Count("rezervacijos", filter=Q(rezervacijos__busena=Rezervacija.Busena.AKTYVI)))
    qs = qs.annotate(laisvos_vietos=Case(
        When(busena=Treniruote.Busena.PASKELBTA, then=F("vietu_limitas")-F("dalyviu_skaicius")),
        default=None, output_field=IntegerField(),
    ))
    template = "admin_treniruotes.html" if request.user.yra_administratorius else "mano_treniruotes.html"
    return render(request, "tvarkarastis/" + template, {"treniruotes": qs, "forma": forma, "dabar": timezone.now()})


@role_required(Naudotojas.Role.TRENERIS)
@require_http_methods(["GET"])
def dalyviai(request, pk):
    treniruote = get_object_or_404(Treniruote, pk=pk, treneris=request.user, busena=Treniruote.Busena.PASKELBTA)
    rezervacijos = treniruote.rezervacijos.filter(busena=Rezervacija.Busena.AKTYVI).select_related("klientas").order_by("klientas__pavarde", "klientas__vardas")
    return render(request, "tvarkarastis/dalyviai.html", {"treniruote": treniruote, "rezervacijos": rezervacijos, "dabar": timezone.now()})


@role_required(*STAFAS)
@require_http_methods(["GET"])
def laikai(request):
    forma = TvarkarascioForma(request.GET)
    for k in ("pavadinimas", "busena"):
        forma.fields.pop(k)
    qs = TrenerioGalimasLaikas.objects.select_related("treneris")
    if request.user.yra_treneris:
        qs = qs.filter(treneris=request.user)
        forma.fields.pop("treneris")
    if forma.is_valid():
        d = forma.cleaned_data
        # Galimi intervalai rodomi, jei bent dalis jų patenka į laikotarpį.
        if d.get("nuo"):
            qs = qs.filter(pabaiga__gt=timezone.make_aware(datetime.combine(d["nuo"], time.min)))
        if d.get("iki"):
            qs = qs.filter(pradzia__lte=timezone.make_aware(datetime.combine(d["iki"], time.max)))
        if d.get("treneris"):
            qs = qs.filter(treneris=d["treneris"])
    else:
        qs = qs.none()
    return render(request, "tvarkarastis/laikai.html", {"laikai": qs, "forma": forma})


@role_required(Naudotojas.Role.TRENERIS)
@require_http_methods(["GET", "POST"])
def laiko_forma(request, pk=None):
    laikas = get_object_or_404(TrenerioGalimasLaikas, pk=pk, treneris=request.user) if pk else TrenerioGalimasLaikas(treneris=request.user)
    forma = LaikoForma(request.POST if request.method == "POST" else None, instance=laikas)
    if request.method == "POST" and forma.is_valid():
        try:
            with transaction.atomic():
                services.uzrakinti()
                if pk:
                    get_object_or_404(TrenerioGalimasLaikas.objects.select_for_update(), pk=pk, treneris=request.user)
                services.tikrinti_laika(request.user, forma.instance)
                forma.save()
                registruoti_veiksma(request.user, services.V.PAKEISTA if pk else services.V.SUKURTA, forma.instance)
        except ValidationError as exc:
            klaidos(forma, exc)
        else:
            messages.success(request, "Galimas darbo laikas išsaugotas.")
            return redirect("tvarkarastis:laikai")
    return render(request, "tvarkarastis/forma.html", {"forma": forma, "pavadinimas": "Galimas darbo laikas", "grizti": "tvarkarastis:laikai"})


@role_required(Naudotojas.Role.TRENERIS)
@require_http_methods(["GET", "POST"])
def laiko_salinimas(request, pk):
    laikas = get_object_or_404(TrenerioGalimasLaikas, pk=pk, treneris=request.user)
    forma = VeiksmoForma(request.POST if request.method == "POST" else None, initial={"versija": 0})
    if request.method == "POST" and forma.is_valid():
        try:
            with transaction.atomic():
                services.uzrakinti()
                laikas = get_object_or_404(TrenerioGalimasLaikas.objects.select_for_update(), pk=pk, treneris=request.user)
                services.tikrinti_laika(request.user, laikas, salinti=True)
                registruoti_veiksma(request.user, services.V.PASALINTA, laikas)
                laikas.delete()
        except ValidationError as exc:
            klaidos(forma, exc)
        else:
            messages.success(request, "Darbo laiko intervalas pašalintas.")
            return redirect("tvarkarastis:laikai")
    return render(request, "tvarkarastis/forma.html", {"forma": forma, "pavadinimas": "Pašalinti darbo laiką", "aprasymas": str(laikas), "grizti": "tvarkarastis:laikai"})


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
@require_http_methods(["GET", "POST"])
def treniruotes_forma(request, pk=None):
    t = get_object_or_404(Treniruote, pk=pk) if pk else None
    p = LaikoPasiulymas.objects.filter(treniruote=t).first() if t else None
    initial = {"versija": p.versija if p else 0}
    if t and not p:
        initial.update({k: getattr(t, k) for k in services.LAUKAI})
    forma = TreniruotesForma(request.POST if request.method == "POST" else None, instance=p, initial=initial)
    if request.method == "POST" and forma.is_valid():
        try:
            services.saugoti_pasiulyma(request.user, forma.cleaned_data, pk)
        except ValidationError as exc:
            klaidos(forma, exc)
        else:
            messages.success(request, "Pasiūlymas išsaugotas ir perduotas treneriui. Paskelbtas tvarkaraštis bus pakeistas tik patvirtinus paskelbimą.")
            return redirect("tvarkarastis:index")
    return render(request, "tvarkarastis/forma.html", {
        "forma": forma, "pavadinimas": "Redaguoti treniruotės pasiūlymą" if t else "Nauja treniruotė",
        "aprasymas": "Pakeitus pasiūlymą reikės naujo trenerio patvirtinimo. Trenerių galimi laikai pateikti žemiau.",
        "grizti": "tvarkarastis:index", "galimi_laikai": TrenerioGalimasLaikas.objects.filter(pabaiga__gt=timezone.now()).select_related("treneris"),
    })


@role_required(*STAFAS)
@require_http_methods(["GET"])
def pasiulymai(request):
    qs = LaikoPasiulymas.objects.select_related("treneris", "treniruote")
    if request.user.yra_treneris:
        qs = qs.filter(treneris=request.user)
    return render(request, "tvarkarastis/pasiulymai.html", {"pasiulymai": qs})


@role_required(Naudotojas.Role.TRENERIS)
@require_http_methods(["GET", "POST"])
def atsakymas(request, pk):
    p = get_object_or_404(LaikoPasiulymas, pk=pk, treneris=request.user)
    forma = AtsakymoForma(request.POST if request.method == "POST" else None, initial={"versija": p.versija})
    if request.method == "POST" and forma.is_valid():
        try:
            services.atsakyti(request.user, pk, forma.cleaned_data)
        except ValidationError as exc:
            klaidos(forma, exc)
        else:
            messages.success(request, "Atsakymas perduotas administratoriui.")
            return redirect("tvarkarastis:pasiulymai")
    return render(request, "tvarkarastis/forma.html", {"forma": forma, "pavadinimas": "Atsakyti į laiko pasiūlymą", "pasiulymas": p, "grizti": "tvarkarastis:pasiulymai"})


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
@require_http_methods(["GET", "POST"])
def veiksmas(request, pk, veiksmas):
    t = get_object_or_404(Treniruote, pk=pk)
    p = LaikoPasiulymas.objects.filter(treniruote=t).first()
    forma = VeiksmoForma(request.POST if request.method == "POST" else None, initial={"versija": p.versija if p else 0})
    pavadinimai = {"paskelbti": "Paskelbti treniruotę", "atsaukti": "Atšaukti treniruotę ir aktyvias rezervacijas", "pasalinti": "Pašalinti treniruotę be rezervacijų istorijos"}
    if request.method == "POST" and forma.is_valid():
        try:
            if veiksmas == "paskelbti":
                services.paskelbti(request.user, pk, forma.cleaned_data["versija"])
            else:
                services.nutraukti(request.user, pk, forma.cleaned_data["versija"], salinti=veiksmas == "pasalinti")
        except ValidationError as exc:
            klaidos(forma, exc)
        else:
            messages.success(request, "Veiksmas atliktas. Susijusiems naudotojams pateikti pranešimai.")
            return redirect("tvarkarastis:index")
    return render(request, "tvarkarastis/forma.html", {"forma": forma, "pavadinimas": pavadinimai[veiksmas], "aprasymas": str(t), "pasiulymas": p, "grizti": "tvarkarastis:index"})


@role_required(*STAFAS)
@require_http_methods(["GET"])
def pranesimai(request):
    return render(request, "tvarkarastis/pranesimai.html", {"pranesimai": request.user.rezervaciju_pranesimai.all()})


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
@require_http_methods(["GET"])
def zurnalas(request):
    irasai = VeiksmuZurnalas.objects.filter(objekto_tipas__in=["treniruote", "laikopasiulymas", "treneriogalimaslaikas", "rezervacija", "lankomumas"]).select_related("vykdytojas")
    return render(request, "tvarkarastis/zurnalas.html", {"puslapis": Paginator(irasai, 50).get_page(request.GET.get("puslapis"))})


@role_required(Naudotojas.Role.TRENERIS)
@require_http_methods(["GET", "POST"])
def lankomumas(request, pk):
    t = get_object_or_404(Treniruote, pk=pk, treneris=request.user, busena=Treniruote.Busena.PASKELBTA)
    rezervacijos = list(t.rezervacijos.filter(busena=Rezervacija.Busena.AKTYVI)
                        .select_related("klientas", "lankomumas__treneris").order_by("klientas__pavarde", "klientas__vardas", "pk"))
    initial = []
    for r in rezervacijos:
        l = getattr(r, "lankomumas", None)
        initial.append(dict(rezervacija=r.pk, versija=l.versija if l else 0, zyma=l.zyma if l else "nepazymeta"))
    formos = LankomumoFormos(request.POST if request.method == "POST" else None, initial=initial, prefix="lankomumas")
    klaida = None
    if request.method == "POST" and formos.is_valid():
        try:
            pakeista = services.saugoti_lankomuma(request.user, pk, formos.cleaned_data)
        except ValidationError as exc:
            klaida = " ".join(exc.messages)
        else:
            messages.success(request, f"Lankomumas išsaugotas. Pakeistų įrašų: {pakeista}.")
            return redirect("tvarkarastis:lankomumas", pk=pk)
    pagal_id = {r.pk: r for r in rezervacijos}
    for forma in formos:
        try:
            forma.rezervacijos_duomenys = pagal_id.get(int(forma["rezervacija"].value()))
        except (ValueError, TypeError):
            forma.rezervacijos_duomenys = None
        forma.fields["zyma"].widget.attrs["aria-label"] = (
            f"{forma.rezervacijos_duomenys.klientas.vardas_pavarde}: lankomumas"
            if forma.rezervacijos_duomenys else "Lankomumo žyma")
        if t.pabaiga > timezone.now():
            forma.fields["zyma"].disabled = True
    return render(request, "tvarkarastis/lankomumas.html", {
        "treniruote": t, "formos": formos, "klaida": klaida, "galima_zymeti": t.pabaiga <= timezone.now(),
    })


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
@require_http_methods(["GET"])
def ataskaitos(request):
    # Numatyta paskutinių 30 dienų ataskaita; aiškiai išvalius filtrus galima
    # pasirinkti ir visą istoriją. CSV naudoja tiksliai tuos pačius filtrus.
    duomenys = request.GET if request.GET else {
        "nuo": timezone.localdate()-timedelta(days=29), "iki": timezone.localdate(),
    }
    forma = AtaskaitosForma(duomenys)
    qs = Treniruote.objects.all()
    galioja = forma.is_valid()
    d = forma.cleaned_data if galioja else {}
    if galioja:
        qs = filtruoti(qs, d)
        if d.get("pavadinimas"):
            qs = qs.filter(pavadinimas__icontains=d["pavadinimas"])
        if d.get("treneris"):
            qs = qs.filter(treneris=d["treneris"])
        if d.get("sale"):
            qs = qs.filter(sale=d["sale"])
        if d.get("busena"):
            qs = qs.filter(busena=d["busena"])
    else:
        qs = qs.none()
    ataskaita = sudaryti_ataskaita(qs, d)
    if galioja and request.GET.get("formatas") == "csv":
        return eksportuoti_csv(ataskaita)
    filtrai = QueryDict(mutable=True)
    for k, v in d.items():
        if v is not None:
            filtrai[k] = v.pk if hasattr(v, "pk") else str(v)
    filtrai["formatas"] = "csv"
    return render(request, "tvarkarastis/ataskaitos.html", {
        **ataskaita, "forma": forma, "galioja": galioja, "csv_filtrai": filtrai.urlencode(),
        "sugeneruota_at": timezone.now(),
    })
