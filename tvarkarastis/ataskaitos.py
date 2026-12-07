"""DR31: visi skaičiai gaunami iš tos pačios agreguotos duomenų bazės užklausos."""
import csv
from decimal import Decimal

from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone

from rezervacijos.models import Rezervacija
from .models import Treniruote


def procentai(sk, is_viso):
    return (Decimal(sk) * 100 / is_viso).quantize(Decimal("0.01")) if is_viso else Decimal("0.00")


def tuscia_suvestine():
    return dict(treniruociu=0, rezervaciju=0, aktyviu=0, atsauktu=0, vietu=0,
                uzimtu=0, dalyvavo=0, nedalyvavo=0, nepazymeta=0, dar_nevertinama=0)


def sudaryti_ataskaita(qs, filtrai, dabar=None):
    dabar = dabar or timezone.now()
    aktyvi = Q(rezervacijos__busena=Rezervacija.Busena.AKTYVI)
    qs = qs.select_related("treneris").annotate(
        rezervaciju=Count("rezervacijos"), aktyviu=Count("rezervacijos", filter=aktyvi),
        atsauktu=Count("rezervacijos", filter=Q(rezervacijos__busena=Rezervacija.Busena.ATSAUKTA)),
        dalyvavo=Count("rezervacijos", filter=aktyvi & Q(rezervacijos__lankomumas__zyma="dalyvavo")),
        nedalyvavo=Count("rezervacijos", filter=aktyvi & Q(rezervacijos__lankomumas__zyma="nedalyvavo")),
    )
    eilutes = []
    for t in qs:
        etapas = "baigtos" if t.pabaiga <= dabar else "busimos" if t.pradzia > dabar else "vykstancios"
        vertinama = t.busena == Treniruote.Busena.PASKELBTA and etapas == "baigtos"
        uzpildymas = procentai(t.aktyviu, t.vietu_limitas) if t.busena == Treniruote.Busena.PASKELBTA else None
        r = dict(treniruote=t, rezervaciju=t.rezervaciju, aktyviu=t.aktyviu, atsauktu=t.atsauktu,
                 laisvos=max(0, t.vietu_limitas-t.aktyviu) if t.busena == Treniruote.Busena.PASKELBTA else None,
                 vertinama=vertinama, uzpildymas=uzpildymas,
                 dalyvavo=t.dalyvavo if vertinama else 0, nedalyvavo=t.nedalyvavo if vertinama else 0,
                 nepazymeta=t.aktyviu-t.dalyvavo-t.nedalyvavo if vertinama else 0)
        if filtrai.get("etapas") and filtrai["etapas"] != etapas:
            continue
        if filtrai.get("lankomumas") and not r[filtrai["lankomumas"]]:
            continue
        nuo, iki = filtrai.get("uzpildymas_nuo"), filtrai.get("uzpildymas_iki")
        if nuo is not None and (uzpildymas is None or uzpildymas < nuo):
            continue
        if iki is not None and (uzpildymas is None or uzpildymas > iki):
            continue
        eilutes.append(r)
    tvarka = filtrai.get("rikiavimas")
    if tvarka == "naujausios":
        eilutes.sort(key=lambda r: (r["treniruote"].pradzia, r["treniruote"].pk), reverse=True)
    elif tvarka in ("uzpildymas", "dalyvavo"):
        eilutes.sort(key=lambda r: r[tvarka] if r[tvarka] is not None else -1, reverse=True)
    else:
        eilutes.sort(key=lambda r: (r["treniruote"].pradzia, r["treniruote"].pk))
    suvestine, treneriai = tuscia_suvestine(), {}
    for r in eilutes:
        t = r["treniruote"]
        g = treneriai.setdefault(t.treneris_id, {**tuscia_suvestine(), "treneris": t.treneris})
        for s in (suvestine, g):
            s["treniruociu"] += 1
            for k in ("rezervaciju", "aktyviu", "atsauktu", "dalyvavo", "nedalyvavo", "nepazymeta"):
                s[k] += r[k]
            if t.busena == Treniruote.Busena.PASKELBTA:
                s["vietu"] += t.vietu_limitas
                s["uzimtu"] += r["aktyviu"]
                if not r["vertinama"]:
                    s["dar_nevertinama"] += r["aktyviu"]
    for s in [suvestine, *treneriai.values()]:
        s["uzpildymas"] = procentai(s["uzimtu"], s["vietu"])
        s["ivertinamu"] = s["dalyvavo"] + s["nedalyvavo"] + s["nepazymeta"]
    return dict(eilutes=eilutes, suvestine=suvestine,
                treneriai=sorted(treneriai.values(), key=lambda s: (s["treneris"].pavarde, s["treneris"].vardas)))


def csv_reiksme(value):
    # Protect spreadsheet applications from formulas in user-entered names.
    value = str(value)
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value


def eksportuoti_csv(ataskaita):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="tvarkarascio-ataskaita.csv"'
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Treniruotė", "Pradžia", "Treneris", "Salė", "Būsena", "Vietų limitas", "Rezervacijų iš viso",
                     "Aktyvios rezervacijos", "Atšauktos rezervacijos", "Laisvos vietos", "Užpildymas (%)",
                     "Dalyvavo", "Nedalyvavo", "Nepažymėta"])
    for r in ataskaita["eilutes"]:
        t = r["treniruote"]
        values = [t.pavadinimas, timezone.localtime(t.pradzia).strftime("%Y-%m-%d %H:%M"),
                  t.treneris.vardas_pavarde, t.get_sale_display(), t.get_busena_display(), t.vietu_limitas,
                  r["rezervaciju"], r["aktyviu"], r["atsauktu"], r["laisvos"] if r["laisvos"] is not None else "",
                  str(r["uzpildymas"]).replace(".", ",") if r["uzpildymas"] is not None else ""]
        values += [r[k] if r["vertinama"] else "" for k in ("dalyvavo", "nedalyvavo", "nepazymeta")]
        writer.writerow([csv_reiksme(v) for v in values])
    return response
