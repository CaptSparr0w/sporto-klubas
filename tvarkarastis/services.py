"""Galutinės PF1 patikros ir pakeitimai vykdomi vienoje transakcijoje."""
from functools import partial

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import get_object_or_404

from bendra.models import VeiksmuZurnalas
from bendra.zurnalas import registruoti_veiksma
from narystes.galiojimas import galiojancios_narystes
from paskyros.laiskai import _siusti
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija, RezervacijosPranesimas
from .models import LaikoPasiulymas, Lankomumas, TrenerioGalimasLaikas, Treniruote, TvarkarascioUzraktas


LAUKAI = ("pavadinimas", "treneris", "sale", "pradzia", "trukme_min", "vietu_limitas")
V = VeiksmuZurnalas.Veiksmas


def uzrakinti():
    # Įrašas sukuriamas duomenų migracija, o ne get_or_create: užraktas turi
    # egzistuoti ir tada, kai dar nėra nė vienos treniruotės ar galimo laiko.
    TvarkarascioUzraktas.objects.select_for_update().get(pk=1)


def informuoti(gavejai, tekstas):
    for naudotojas in {n.pk: n for n in gavejai}.values():
        # Ta pati infrastruktūra kaip rezervacijų administravimo pranešimams.
        RezervacijosPranesimas.objects.create(klientas=naudotojas, tekstas=tekstas)
        transaction.on_commit(partial(_siusti, naudotojas.el_pastas, "Sporto klubo tvarkaraštis", tekstas))


def administratoriai():
    return Naudotojas.objects.filter(role=Naudotojas.Role.ADMINISTRATORIUS).exclude(
        paskyros_busena=Naudotojas.Busena.DEAKTYVUOTA)


def telpa(pradzia, pabaiga, intervalai):
    """Padengimas, įskaitant gretimus arba persidengiančius intervalus."""
    iki = pradzia
    for nuo, galas in sorted(intervalai):
        if nuo > iki:
            break
        iki = max(iki, galas)
        if iki >= pabaiga:
            return True
    return False


def tikrinti_treniruote(t):
    t.full_clean(exclude=["busena", "paskelbta_at"])
    try:
        pabaiga = t.pabaiga
    except OverflowError:
        raise ValidationError("Treniruotės trukmė arba data per didelė.")
    if t.pradzia <= timezone.now():
        raise ValidationError("Treniruotės pradžia turi būti ateityje.")
    if not t.treneris.yra_treneris or not t.treneris.is_active or not t.treneris.paskyra_patvirtinta:
        raise ValidationError("Pasirinkite aktyvų, patvirtintą trenerį.")
    intervalai = TrenerioGalimasLaikas.objects.filter(treneris=t.treneris).values_list("pradzia", "pabaiga")
    if not telpa(t.pradzia, pabaiga, intervalai):
        raise ValidationError("Treniruotė netelpa į trenerio pateiktą galimą darbo laiką.")
    kitos = Treniruote.objects.filter(busena=Treniruote.Busena.PASKELBTA, pradzia__lt=pabaiga).filter(
        Q(treneris=t.treneris) | Q(sale=t.sale)).exclude(pk=t.pk)
    for kita in kitos:
        if kita.pabaiga > t.pradzia:
            kas = "Treneris" if kita.treneris_id == t.treneris_id else "Salė"
            raise ValidationError(f"{kas} užimta(s): {kita}.")
    if t.pk:
        rezervacijos = list(Rezervacija.objects.filter(treniruote_id=t.pk, busena=Rezervacija.Busena.AKTYVI)
                            .select_related("klientas"))
        if len(rezervacijos) > t.vietu_limitas:
            raise ValidationError(f"Vietų limitas negali būti mažesnis už aktyvių rezervacijų skaičių ({len(rezervacijos)}).")
        originalas = Treniruote.objects.get(pk=t.pk)
        if originalas.pradzia != t.pradzia:
            for r in rezervacijos:
                if not galiojancios_narystes(r.klientas, timezone.localdate(t.pradzia)).select_for_update().exists():
                    raise ValidationError(f"Kliento {r.klientas.vardas_pavarde} narystė nauju treniruotės laiku negalios.")


def tikrinti_laika(treneris, laikas=None, salinti=False):
    intervalai = list(TrenerioGalimasLaikas.objects.filter(treneris=treneris)
                     .exclude(pk=laikas.pk if laikas else None).values_list("pradzia", "pabaiga"))
    if not salinti:
        laikas.full_clean()
        if laikas.pabaiga <= timezone.now():
            raise ValidationError("Galimas darbo laikas turi baigtis ateityje.")
        intervalai.append((laikas.pradzia, laikas.pabaiga))
    for t in Treniruote.objects.filter(treneris=treneris, busena=Treniruote.Busena.PASKELBTA):
        if t.pabaiga > timezone.now() and not telpa(t.pradzia, t.pabaiga, intervalai):
            raise ValidationError(f"Pakeitimas negalimas: paskelbta treniruotė „{t}“ liktų už galimo darbo laiko ribų.")


def kandidatas(p):
    t = Treniruote(pk=p.treniruote_id, **{k: getattr(p, k) for k in LAUKAI})
    t._state.adding = False
    return t


def tikrinti_versija(p, versija):
    if (p.versija if p else 0) != versija:
        raise ValidationError("Duomenys jau pasikeitė. Atnaujinkite puslapį ir pakartokite veiksmą.")


@transaction.atomic
def saugoti_pasiulyma(vykdytojas, duomenys, pk=None):
    uzrakinti()
    t = Treniruote.objects.select_for_update().get(pk=pk) if pk else None
    p = LaikoPasiulymas.objects.filter(treniruote=t).first() if t else None
    tikrinti_versija(p, duomenys["versija"])
    if t and (t.busena == Treniruote.Busena.ATSAUKTA or t.pradzia <= timezone.now()):
        raise ValidationError("Atšauktos arba prasidėjusios treniruotės redaguoti negalima.")
    nauja = Treniruote(pk=pk, **{k: duomenys[k] for k in LAUKAI})
    if pk:
        nauja._state.adding = False
    tikrinti_treniruote(nauja)
    if not t:
        nauja.save()
        t = nauja
        registruoti_veiksma(vykdytojas, V.SUKURTA, t)
    senas_treneris = p.treneris if p else None
    if p is None:
        p = LaikoPasiulymas(treniruote=t)
        veiksmas = V.SUKURTA
    else:
        veiksmas = V.PAKEISTA
        p.versija += 1
    for k in LAUKAI:
        setattr(p, k, duomenys[k])
    p.busena, p.atsakymas, p.atsakyta_at = LaikoPasiulymas.Busena.LAUKIA, "", None
    p.save()
    registruoti_veiksma(vykdytojas, veiksmas, p)
    tekstas = f"Pateiktas treniruotės laiko pasiūlymas: {p.pavadinimas}, {timezone.localtime(p.pradzia):%Y-%m-%d %H:%M}, {p.trukme_min} min., {p.get_sale_display()}. Versija {p.versija}. Atsakykite skiltyje „Laiko pasiūlymai“."
    informuoti([p.treneris], tekstas)
    if senas_treneris and senas_treneris != p.treneris:
        informuoti([senas_treneris], f"Ankstesnis laiko pasiūlymas „{p.pavadinimas}“ nebegalioja: pasiūlytas kitas treneris.")
    return t


@transaction.atomic
def atsakyti(vykdytojas, pk, duomenys):
    uzrakinti()
    p = LaikoPasiulymas.objects.select_for_update().get(pk=pk, treneris=vykdytojas)
    tikrinti_versija(p, duomenys["versija"])
    if p.busena != LaikoPasiulymas.Busena.LAUKIA or p.pradzia <= timezone.now():
        raise ValidationError("Į šį pasiūlymą atsakyti nebegalima.")
    p.busena = (LaikoPasiulymas.Busena.PATVIRTINTA if duomenys["sprendimas"] == "patvirtinti"
                else LaikoPasiulymas.Busena.ATMESTA)
    p.atsakymas, p.atsakyta_at = duomenys["atsakymas"], timezone.now()
    p.save()
    registruoti_veiksma(vykdytojas, V.PAKEISTA, p)
    informuoti(administratoriai(), f"{vykdytojas.vardas_pavarde}: {p}. Komentaras: {p.atsakymas or '–'}")


@transaction.atomic
def paskelbti(vykdytojas, pk, versija):
    uzrakinti()
    t = Treniruote.objects.select_for_update().get(pk=pk)
    p = LaikoPasiulymas.objects.filter(treniruote=t).first()
    tikrinti_versija(p, versija)
    if t.busena == Treniruote.Busena.ATSAUKTA or not p or p.busena != LaikoPasiulymas.Busena.PATVIRTINTA:
        raise ValidationError("Paskelbti galima tik naujausią trenerio patvirtintą pasiūlymą.")
    nauja = kandidatas(p)
    tikrinti_treniruote(nauja)
    senas_treneris = t.treneris
    anksciau = f"{t}, {t.get_sale_display()}, treneris {senas_treneris.vardas_pavarde}"
    klientai = [r.klientas for r in t.rezervacijos.filter(busena=Rezervacija.Busena.AKTYVI).select_related("klientas")]
    for k in LAUKAI:
        setattr(t, k, getattr(p, k))
    t.busena, t.paskelbta_at = Treniruote.Busena.PASKELBTA, timezone.now()
    t.save()
    p.busena = LaikoPasiulymas.Busena.PASKELBTA
    p.save()
    registruoti_veiksma(vykdytojas, V.PAKEISTA, t)
    registruoti_veiksma(vykdytojas, V.PAKEISTA, p)
    informuoti([senas_treneris, t.treneris] + klientai,
               f"Paskelbtas tvarkaraštis: {t}, {t.trukme_min} min., {t.get_sale_display()}, treneris {t.treneris.vardas_pavarde}. Ankstesni duomenys: {anksciau}.")


@transaction.atomic
def nutraukti(vykdytojas, pk, versija, salinti=False):
    uzrakinti()
    t = Treniruote.objects.select_for_update().get(pk=pk)
    p = LaikoPasiulymas.objects.filter(treniruote=t).first()
    tikrinti_versija(p, versija)
    if salinti:
        if t.rezervacijos.exists():
            raise ValidationError("Treniruotė turi rezervacijų istoriją. Galite ją atšaukti, bet negalite pašalinti.")
    elif t.busena == Treniruote.Busena.ATSAUKTA:
        raise ValidationError("Treniruotė jau atšaukta.")
    gavejai = [t.treneris] + ([p.treneris] if p else [])
    dabar = timezone.now()
    for r in t.rezervacijos.select_for_update().filter(busena=Rezervacija.Busena.AKTYVI).select_related("klientas"):
        gavejai.append(r.klientas)
        r.busena, r.atsaukta_at, r.keista_at = Rezervacija.Busena.ATSAUKTA, dabar, dabar
        r.save(update_fields=["busena", "atsaukta_at", "keista_at"])
        registruoti_veiksma(vykdytojas, V.ATSAUKTA, r)
    registruoti_veiksma(vykdytojas, V.PASALINTA if salinti else V.ATSAUKTA, t)
    informuoti(gavejai, f"Treniruotė {'pašalinta' if salinti else 'atšaukta'}: {t}, {t.get_sale_display()}. Aktyvios rezervacijos atšauktos.")
    if salinti:
        t.delete()
    else:
        t.busena = Treniruote.Busena.ATSAUKTA
        t.save(update_fields=["busena", "keista_at"])
        if p:
            p.busena = LaikoPasiulymas.Busena.ATSAUKTA
            p.save()
            registruoti_veiksma(vykdytojas, V.ATSAUKTA, p)


@transaction.atomic
def saugoti_lankomuma(vykdytojas, pk, duomenys):
    """Visas dalyvių sąrašas išsaugomas kartu arba nekeičiamas nė vienas įrašas."""
    if not vykdytojas.yra_treneris:
        raise PermissionDenied
    t = get_object_or_404(Treniruote.objects.select_for_update(), pk=pk, treneris=vykdytojas)
    if t.busena != Treniruote.Busena.PASKELBTA or t.pabaiga > timezone.now():
        raise ValidationError("Lankomumą galima žymėti tik pasibaigus paskelbtai treniruotei.")
    rezervacijos = list(t.rezervacijos.select_for_update().filter(busena=Rezervacija.Busena.AKTYVI))
    ids = {r.pk for r in rezervacijos}
    if any(not {"rezervacija", "versija", "zyma"}.issubset(d) for d in duomenys):
        raise ValidationError("Pateikti ne visi lankomumo duomenys. Atnaujinkite puslapį.")
    if len(duomenys) != len(ids) or {d["rezervacija"] for d in duomenys} != ids:
        raise ValidationError("Dalyvių sąrašas pasikeitė arba pateikta svetima rezervacija. Atnaujinkite puslapį.")
    esami = {l.rezervacija_id: l for l in Lankomumas.objects.select_for_update().filter(rezervacija_id__in=ids)}
    for d in duomenys:
        l = esami.get(d["rezervacija"])
        if (l.versija if l else 0) != d["versija"]:
            raise ValidationError("Lankomumo duomenys jau pasikeitė. Atnaujinkite puslapį ir pakartokite veiksmą.")
        if d["zyma"] not in Lankomumas.Zyma.values:
            raise ValidationError("Neteisinga lankomumo žyma.")
    pakeista = 0
    for d in duomenys:
        l = esami.get(d["rezervacija"])
        if (l.zyma if l else Lankomumas.Zyma.NEPAZYMETA) == d["zyma"]:
            continue
        veiksmas = V.PAKEISTA if l else V.SUKURTA
        if l:
            l.versija += 1
        else:
            l = Lankomumas(rezervacija_id=d["rezervacija"])
        l.zyma, l.treneris, l.zymeta_at = d["zyma"], vykdytojas, timezone.now()
        l.save()
        registruoti_veiksma(vykdytojas, veiksmas, l)
        pakeista += 1
    return pakeista
