"""
Paskyrų langai: registracija, el. pašto patvirtinimas, prisijungimas,
administratoriaus prisijungimo kodas, slaptažodžio atkūrimas, profilis
ir naudotojų administravimas (DR1–DR5, NR28–NR30).
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from bendra.models import VeiksmuZurnalas
from bendra.zurnalas import registruoti_veiksma

from . import laiskai, zetonai
from .decorators import role_required
from .forms import (
    AdminKodoForma,
    NaudotojoAdministravimoForma,
    NaujoSlaptazodzioForma,
    PrisijungimoForma,
    ProfilioForma,
    RegistracijosForma,
    SlaptazodzioPriminimoForma,
)
from .models import Naudotojas, PaskyrosZetonas

logger = logging.getLogger(__name__)

SESIJOS_2FA_NAUDOTOJAS = "admin_2fa_naudotojas"
SESIJOS_2FA_BANDYMAI = "admin_2fa_bandymai"
SESIJOS_2FA_NEXT = "admin_2fa_next"


def _saugus_next(request):
    """Grąžina next adresą tik jei jis veda į šią pačią svetainę."""
    nuoroda = request.POST.get("next") or request.GET.get("next")
    if nuoroda and url_has_allowed_host_and_scheme(nuoroda, allowed_hosts={request.get_host()}):
        return nuoroda
    return None


def _prijungti(request, naudotojas, next_url=None):
    login(request, naudotojas, backend="django.contrib.auth.backends.ModelBackend")
    return redirect(next_url or settings.LOGIN_REDIRECT_URL)


# ---------------------------------------------------------------------------
# DR1: registracija
# ---------------------------------------------------------------------------
def registracija(request):
    if request.user.is_authenticated:
        return redirect("bendra:pradzia")

    forma = RegistracijosForma(request.POST or None)
    if request.method == "POST" and forma.is_valid():
        naudotojas = forma.save()
        zetonas = zetonai.sukurti_nuorodos_zetona(
            naudotojas,
            PaskyrosZetonas.Paskirtis.EL_PASTO_PATVIRTINIMAS,
            timedelta(hours=settings.PATVIRTINIMO_NUORODOS_GALIOJIMAS_VAL),
        )
        laiskai.siusti_patvirtinimo_laiska(request, naudotojas, zetonas)
        messages.success(
            request,
            "Paskyra sukurta. Išsiuntėme patvirtinimo laišką – atidarykite jame esančią nuorodą "
            "ir prisijunkite.",
        )
        return redirect("paskyros:prisijungimas")

    return render(request, "paskyros/registracija.html", {"forma": forma})


# ---------------------------------------------------------------------------
# DR2: el. pašto patvirtinimas
# ---------------------------------------------------------------------------
def patvirtinti_el_pasta(request, zetonas):
    irasas = zetonai.rasti_galiojanti_zetona(zetonas, PaskyrosZetonas.Paskirtis.EL_PASTO_PATVIRTINIMAS)
    if irasas is None:
        return render(request, "paskyros/nuoroda_negalioja.html", status=400)

    naudotojas = irasas.naudotojas
    zetonai.pazymeti_panaudota(irasas)
    if naudotojas.paskyros_busena == Naudotojas.Busena.NEPATVIRTINTA:
        naudotojas.paskyros_busena = Naudotojas.Busena.PATVIRTINTA
        naudotojas.patvirtinta_at = timezone.now()
        naudotojas.save(update_fields=["paskyros_busena", "patvirtinta_at"])

    messages.success(request, "El. pašto adresas patvirtintas. Dabar galite naudotis visomis sistemos funkcijomis.")
    if request.user.is_authenticated:
        return redirect("bendra:pradzia")
    return redirect("paskyros:prisijungimas")


@require_POST
@login_required
def siusti_patvirtinima_is_naujo(request):
    naudotojas = request.user
    if naudotojas.paskyra_patvirtinta:
        messages.info(request, "Jūsų paskyra jau patvirtinta.")
    else:
        zetonas = zetonai.sukurti_nuorodos_zetona(
            naudotojas,
            PaskyrosZetonas.Paskirtis.EL_PASTO_PATVIRTINIMAS,
            timedelta(hours=settings.PATVIRTINIMO_NUORODOS_GALIOJIMAS_VAL),
        )
        laiskai.siusti_patvirtinimo_laiska(request, naudotojas, zetonas)
        messages.success(request, "Išsiuntėme naują patvirtinimo laišką. Ankstesnė nuoroda nebegalioja.")
    return redirect("paskyros:profilis")


# ---------------------------------------------------------------------------
# DR3: prisijungimas, blokavimas po nesėkmingų bandymų, administratoriaus kodas
# ---------------------------------------------------------------------------
def prisijungimas(request):
    if request.user.is_authenticated:
        return redirect("bendra:pradzia")

    forma = PrisijungimoForma(request.POST or None)
    kontekstas = {"forma": forma, "next": _saugus_next(request) or ""}
    if request.method == "POST" and forma.is_valid():
        el_pastas = forma.cleaned_data["el_pastas"]
        slaptazodis = forma.cleaned_data["slaptazodis"]
        naudotojas = Naudotojas.objects.filter(el_pastas__iexact=el_pastas).first()

        if naudotojas and naudotojas.laikinai_uzblokuota():
            liko_min = int((naudotojas.blokuota_iki - timezone.now()).total_seconds() // 60) + 1
            forma.add_error(
                None,
                f"Per daug nesėkmingų bandymų. Prisijungimas laikinai užblokuotas – "
                f"bandykite po {liko_min} min. arba atkurkite slaptažodį.",
            )
            return render(request, "paskyros/prisijungimas.html", kontekstas)

        patvirtintas = authenticate(request, username=el_pastas, password=slaptazodis)

        if patvirtintas is None:
            if naudotojas and naudotojas.is_active:
                naudotojas.nesekmingi_bandymai += 1
                if naudotojas.nesekmingi_bandymai >= settings.PRISIJUNGIMO_BANDYMU_LIMITAS:
                    naudotojas.blokuota_iki = timezone.now() + timedelta(minutes=settings.BLOKAVIMO_TRUKME_MIN)
                    naudotojas.nesekmingi_bandymai = 0
                    logger.warning("Paskyra %s laikinai užblokuota po nesėkmingų bandymų", naudotojas.pk)
                naudotojas.save(update_fields=["nesekmingi_bandymai", "blokuota_iki"])
            forma.add_error(None, "Neteisingas el. paštas arba slaptažodis. Patikrinkite duomenis ir bandykite dar kartą.")
            return render(request, "paskyros/prisijungimas.html", kontekstas)

        # Sėkmingas slaptažodžio patikrinimas – nuliname bandymų skaitliuką
        if patvirtintas.nesekmingi_bandymai or patvirtintas.blokuota_iki:
            patvirtintas.nesekmingi_bandymai = 0
            patvirtintas.blokuota_iki = None
            patvirtintas.save(update_fields=["nesekmingi_bandymai", "blokuota_iki"])

        if patvirtintas.yra_administratorius:
            # NR29: administratoriui papildomai siunčiamas vienkartinis kodas
            kodas = zetonai.sukurti_admin_koda(
                patvirtintas, timedelta(minutes=settings.ADMIN_KODO_GALIOJIMAS_MIN)
            )
            laiskai.siusti_admin_koda(patvirtintas, kodas)
            request.session[SESIJOS_2FA_NAUDOTOJAS] = patvirtintas.pk
            request.session[SESIJOS_2FA_BANDYMAI] = 0
            request.session[SESIJOS_2FA_NEXT] = _saugus_next(request)
            return redirect("paskyros:admin_kodas")

        return _prijungti(request, patvirtintas, _saugus_next(request))

    return render(request, "paskyros/prisijungimas.html", kontekstas)


def admin_kodas(request):
    naudotojo_id = request.session.get(SESIJOS_2FA_NAUDOTOJAS)
    if not naudotojo_id:
        return redirect("paskyros:prisijungimas")
    naudotojas = get_object_or_404(Naudotojas, pk=naudotojo_id)

    forma = AdminKodoForma(request.POST or None)
    if request.method == "POST" and forma.is_valid():
        if zetonai.patikrinti_admin_koda(naudotojas, forma.cleaned_data["kodas"]):
            next_url = request.session.get(SESIJOS_2FA_NEXT)
            for raktas in (SESIJOS_2FA_NAUDOTOJAS, SESIJOS_2FA_BANDYMAI, SESIJOS_2FA_NEXT):
                request.session.pop(raktas, None)
            return _prijungti(request, naudotojas, next_url)

        bandymai = request.session.get(SESIJOS_2FA_BANDYMAI, 0) + 1
        request.session[SESIJOS_2FA_BANDYMAI] = bandymai
        if bandymai >= settings.ADMIN_KODO_BANDYMU_LIMITAS:
            request.session.flush()
            messages.error(request, "Per daug neteisingų kodų. Prisijunkite iš naujo – gausite naują kodą.")
            return redirect("paskyros:prisijungimas")
        forma.add_error("kodas", "Kodas neteisingas arba nebegalioja. Patikrinkite el. laišką.")

    return render(request, "paskyros/admin_kodas.html", {"forma": forma, "el_pastas": naudotojas.el_pastas})


@require_POST
def atsijungimas(request):
    logout(request)
    messages.info(request, "Atsijungėte.")
    return redirect("paskyros:prisijungimas")


# ---------------------------------------------------------------------------
# DR4: slaptažodžio atkūrimas
# ---------------------------------------------------------------------------
def slaptazodzio_priminimas(request):
    forma = SlaptazodzioPriminimoForma(request.POST or None)
    if request.method == "POST" and forma.is_valid():
        naudotojas = Naudotojas.objects.filter(el_pastas__iexact=forma.cleaned_data["el_pastas"]).first()
        if naudotojas and naudotojas.is_active:
            zetonas = zetonai.sukurti_nuorodos_zetona(
                naudotojas,
                PaskyrosZetonas.Paskirtis.SLAPTAZODZIO_ATKURIMAS,
                timedelta(minutes=settings.ATKURIMO_NUORODOS_GALIOJIMAS_MIN),
            )
            laiskai.siusti_atkurimo_laiska(request, naudotojas, zetonas)
        # Pranešimas vienodas, kad nebūtų galima sužinoti, ar el. paštas registruotas
        messages.info(
            request,
            "Jei šis el. pašto adresas užregistruotas, išsiuntėme slaptažodžio atkūrimo nuorodą. "
            "Patikrinkite el. paštą.",
        )
        return redirect("paskyros:prisijungimas")

    return render(request, "paskyros/slaptazodzio_priminimas.html", {"forma": forma})


def slaptazodzio_atkurimas(request, zetonas):
    irasas = zetonai.rasti_galiojanti_zetona(zetonas, PaskyrosZetonas.Paskirtis.SLAPTAZODZIO_ATKURIMAS)
    if irasas is None:
        return render(request, "paskyros/nuoroda_negalioja.html", status=400)

    naudotojas = irasas.naudotojas
    forma = NaujoSlaptazodzioForma(naudotojas, request.POST or None)
    if request.method == "POST" and forma.is_valid():
        naudotojas.set_password(forma.cleaned_data["slaptazodis1"])
        naudotojas.slaptazodis_keistas_at = timezone.now()
        naudotojas.nesekmingi_bandymai = 0
        naudotojas.blokuota_iki = None
        naudotojas.save(update_fields=["password", "slaptazodis_keistas_at", "nesekmingi_bandymai", "blokuota_iki"])
        zetonai.pazymeti_panaudota(irasas)
        messages.success(request, "Slaptažodis pakeistas. Prisijunkite su nauju slaptažodžiu.")
        return redirect("paskyros:prisijungimas")

    return render(request, "paskyros/slaptazodzio_atkurimas.html", {"forma": forma})


# ---------------------------------------------------------------------------
# DR5: profilio peržiūra ir redagavimas
# ---------------------------------------------------------------------------
@login_required
def profilis(request):
    forma = ProfilioForma(request.POST or None, instance=request.user)
    if request.method == "POST" and forma.is_valid():
        naudotojas = forma.save(commit=False)
        naudotojas.profilis_keistas_at = timezone.now()
        naudotojas.save()
        messages.success(request, "Profilio duomenys išsaugoti.")
        return redirect("paskyros:profilis")
    return render(request, "paskyros/profilis.html", {"forma": forma})


# ---------------------------------------------------------------------------
# Administratorius: naudotojų sąrašas, kūrimas ir redagavimas (DR5, rolės)
# ---------------------------------------------------------------------------
@role_required(Naudotojas.Role.ADMINISTRATORIUS)
def naudotoju_sarasas(request):
    naudotojai = Naudotojas.objects.all()
    paieska = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    if paieska:
        naudotojai = naudotojai.filter(
            Q(vardas__icontains=paieska) | Q(pavarde__icontains=paieska) | Q(el_pastas__icontains=paieska)
        )
    if role in Naudotojas.Role.values:
        naudotojai = naudotojai.filter(role=role)

    puslapis = Paginator(naudotojai, 20).get_page(request.GET.get("puslapis"))
    return render(
        request,
        "paskyros/naudotoju_sarasas.html",
        {"puslapis": puslapis, "paieska": paieska, "role": role, "roles": Naudotojas.Role.choices},
    )


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
def naudotojo_kurimas(request):
    forma = NaudotojoAdministravimoForma(
        request.POST or None,
        initial={"paskyros_busena": Naudotojas.Busena.PATVIRTINTA},
        redaguoja=request.user,
    )
    if request.method == "POST" and forma.is_valid():
        naudotojas = forma.save(commit=False)
        naudotojas.sutikimas_at = timezone.now()
        naudotojas.save()
        registruoti_veiksma(request.user, VeiksmuZurnalas.Veiksmas.SUKURTA, naudotojas)
        messages.success(request, f"Naudotojas sukurtas: {naudotojas.vardas_pavarde}.")
        return redirect("paskyros:naudotoju_sarasas")
    return render(request, "paskyros/naudotojo_forma.html", {"forma": forma, "naujas": True})


@role_required(Naudotojas.Role.ADMINISTRATORIUS)
def naudotojo_redagavimas(request, pk):
    naudotojas = get_object_or_404(Naudotojas, pk=pk)
    forma = NaudotojoAdministravimoForma(request.POST or None, instance=naudotojas, redaguoja=request.user)
    if request.method == "POST" and forma.is_valid():
        naudotojas = forma.save(commit=False)
        naudotojas.profilis_keistas_at = timezone.now()
        naudotojas.save()
        if naudotojas.pk == request.user.pk and forma.cleaned_data.get("slaptazodis1"):
            # Pakeitus savo slaptažodį, administratorius neatjungiamas
            update_session_auth_hash(request, naudotojas)
        registruoti_veiksma(request.user, VeiksmuZurnalas.Veiksmas.PAKEISTA, naudotojas)
        messages.success(request, f"Naudotojo duomenys išsaugoti: {naudotojas.vardas_pavarde}.")
        return redirect("paskyros:naudotoju_sarasas")
    return render(
        request, "paskyros/naudotojo_forma.html", {"forma": forma, "naujas": False, "naudotojas": naudotojas}
    )
