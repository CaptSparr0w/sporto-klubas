"""
Pradiniai testiniai duomenys visoms 9 lentelėms.

Paleidimas:
    python manage.py uzpildyti_duomenis              # tik jei duomenų bazė tuščia
    python manage.py uzpildyti_duomenis --perrasyti  # ištrina esamus duomenis ir sukuria iš naujo

Duomenys dirbtiniai (NR17: testavimui nenaudojami tikri asmens duomenys).
"""
import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from bendra.models import VeiksmuZurnalas
from narystes.models import Mokejimas, Naryste, NarystesPlanas
from paskyros import zetonai
from paskyros.models import Naudotojas, PaskyrosZetonas
from rezervacijos.models import Rezervacija
from tvarkarastis.models import TrenerioGalimasLaikas, Treniruote

ADMIN_SLAPTAZODIS = "Admin12345"
TRENERIO_SLAPTAZODIS = "Treneris123"
KLIENTO_SLAPTAZODIS = "Klientas123"

# (pavadinimas, trenerio raktas, salė, valanda, minutės, trukmė, vietų limitas, savaitės dienos 0=pirmadienis)
TRENIRUOCIU_SABLONAI = [
    ("Funkcinė treniruotė", "jonas", Treniruote.Sale.DIDZIOJI, 9, 0, 60, 15, range(0, 5)),
    ("Jėgos treniruotė", "jonas", Treniruote.Sale.TRENIRUOKLIU, 12, 0, 60, 8, range(0, 5)),
    ("Joga", "egle", Treniruote.Sale.JOGOS, 13, 0, 75, 12, range(0, 5)),
    ("Pilatesas", "egle", Treniruote.Sale.MAZOJI, 18, 0, 60, 10, (0, 2, 4)),
    ("Kikboksas", "tomas", Treniruote.Sale.DIDZIOJI, 17, 0, 60, 16, (1, 3)),
    ("Crossfit", "tomas", Treniruote.Sale.DIDZIOJI, 19, 0, 60, 12, (0, 2, 4)),
    ("Savaitgalio joga", "egle", Treniruote.Sale.JOGOS, 10, 0, 75, 12, (5,)),
]

# Trenerių galimas darbo laikas: (darbo dienos, nuo, iki)
TRENERIU_LAIKAI = {
    "jonas": [(range(0, 5), 8, 14)],
    "egle": [(range(0, 5), 12, 20), ((5,), 10, 14)],
    "tomas": [(range(0, 5), 16, 21)],
}

PAPILDOMI_KLIENTAI = [
    ("Lukas", "Butkus"), ("Gabija", "Paulauskaitė"), ("Mantas", "Urbonas"), ("Austėja", "Žukauskaitė"),
    ("Dovydas", "Navickas"), ("Rugilė", "Mockutė"), ("Paulius", "Kavaliauskas"), ("Emilija", "Balčiūnaitė"),
    ("Karolis", "Ramanauskas"), ("Ugnė", "Adomaitytė"),
]


def vietinis_laikas(diena, valanda, minutes=0):
    return timezone.make_aware(datetime.combine(diena, time(valanda, minutes)))


class Command(BaseCommand):
    help = "Užpildo duomenų bazę testiniais duomenimis (naudotojai, narystės, mokėjimai, treniruotės, rezervacijos)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--perrasyti",
            action="store_true",
            help="Prieš kuriant ištrinti visus esamus sistemos duomenis.",
        )

    def handle(self, *args, **options):
        if Naudotojas.objects.exists() and not options["perrasyti"]:
            raise CommandError(
                "Duomenų bazėje jau yra naudotojų. Paleiskite su --perrasyti, jei norite ištrinti ir sukurti iš naujo."
            )

        self.rng = random.Random(2026)
        self.dabar = timezone.now()
        self.siandien = timezone.localdate()
        self.operacijos_nr = 0

        with transaction.atomic():
            if options["perrasyti"]:
                self.istrinti()
            self.sukurti_naudotojus()
            self.sukurti_planus()
            self.sukurti_narystes()
            self.sukurti_trenerio_laikus()
            self.sukurti_treniruotes()
            self.sukurti_rezervacijas()
            self.sukurti_zetonus()

        self.isvesti_santrauka()

    # ------------------------------------------------------------------
    def istrinti(self):
        for modelis in (
            Rezervacija, VeiksmuZurnalas, Mokejimas, Naryste, NarystesPlanas,
            Treniruote, TrenerioGalimasLaikas, PaskyrosZetonas,
        ):
            modelis.objects.all().delete()
        from django.contrib.admin.models import LogEntry
        LogEntry.objects.all().delete()
        Naudotojas.objects.all().delete()
        self.stdout.write("Esami duomenys ištrinti.")

    def _naudotojas(self, el_pastas, maisa, vardas, pavarde, role, patvirtintas=True, telefonas=""):
        registruota = self.dabar - timedelta(days=self.rng.randint(30, 200))
        return Naudotojas.objects.create(
            el_pastas=el_pastas,
            password=maisa,
            vardas=vardas,
            pavarde=pavarde,
            role=role,
            telefonas=telefonas or f"+3706{self.rng.randint(1000000, 9999999)}",
            paskyros_busena=Naudotojas.Busena.PATVIRTINTA if patvirtintas else Naudotojas.Busena.NEPATVIRTINTA,
            registruota_at=registruota,
            sutikimas_at=registruota,
            patvirtinta_at=registruota + timedelta(minutes=5) if patvirtintas else None,
        )

    def sukurti_naudotojus(self):
        admin_maisa = make_password(ADMIN_SLAPTAZODIS)
        trenerio_maisa = make_password(TRENERIO_SLAPTAZODIS)
        kliento_maisa = make_password(KLIENTO_SLAPTAZODIS)
        R = Naudotojas.Role

        self.admin = self._naudotojas("admin@sportoklubas.lt", admin_maisa, "Rasa", "Vaitkienė", R.ADMINISTRATORIUS)
        self.treneriai = {
            "jonas": self._naudotojas("jonas.treneris@sportoklubas.lt", trenerio_maisa, "Jonas", "Petraitis", R.TRENERIS),
            "egle": self._naudotojas("egle.trenere@sportoklubas.lt", trenerio_maisa, "Eglė", "Kazlauskienė", R.TRENERIS),
            "tomas": self._naudotojas("tomas.treneris@sportoklubas.lt", trenerio_maisa, "Tomas", "Jankauskas", R.TRENERIS),
        }
        self.klientai = {
            "ona": self._naudotojas("ona@pastas.lt", kliento_maisa, "Ona", "Jonaitė", R.KLIENTAS),
            "petras": self._naudotojas("petras@pastas.lt", kliento_maisa, "Petras", "Petrauskas", R.KLIENTAS),
            "ieva": self._naudotojas("ieva@pastas.lt", kliento_maisa, "Ieva", "Ivanauskaitė", R.KLIENTAS),
            "marius": self._naudotojas("marius@pastas.lt", kliento_maisa, "Marius", "Stankevičius", R.KLIENTAS),
            "agne": self._naudotojas("agne@pastas.lt", kliento_maisa, "Agnė", "Kairytė", R.KLIENTAS),
            "darius": self._naudotojas("darius@pastas.lt", kliento_maisa, "Darius", "Vaitkus", R.KLIENTAS, patvirtintas=False),
        }
        self.papildomi = [
            self._naudotojas(f"klientas{i:02d}@pastas.lt", kliento_maisa, vardas, pavarde, R.KLIENTAS)
            for i, (vardas, pavarde) in enumerate(PAPILDOMI_KLIENTAI, start=1)
        ]

    def sukurti_planus(self):
        B = NarystesPlanas.Busena
        self.planai = {
            "menesio": NarystesPlanas.objects.create(
                pavadinimas="Mėnesio narystė", trukme_dienomis=30, kaina=Decimal("39.00"),
                aprasymas="Neribotas apsilankymų skaičius 30 dienų. Automatiškai nepratęsiama.",
            ),
            "triju": NarystesPlanas.objects.create(
                pavadinimas="Trijų mėnesių narystė", trukme_dienomis=90, kaina=Decimal("99.00"),
                aprasymas="Neribotas apsilankymų skaičius 90 dienų. Automatiškai nepratęsiama.",
            ),
            "metinis": NarystesPlanas.objects.create(
                pavadinimas="Metinė narystė", trukme_dienomis=365, kaina=Decimal("349.00"),
                aprasymas="Neribotas apsilankymų skaičius 365 dienas. Automatiškai nepratęsiama.",
            ),
            "studentu": NarystesPlanas.objects.create(
                pavadinimas="Studentų mėnesio narystė", trukme_dienomis=30, kaina=Decimal("29.00"),
                aprasymas="Galioja pateikus galiojantį studento pažymėjimą.",
            ),
            "rytinis": NarystesPlanas.objects.create(
                pavadinimas="Rytinė narystė (nebeparduodama)", trukme_dienomis=30, kaina=Decimal("25.00"),
                aprasymas="Senas planas, išlaikytas istorijai.", busena=B.NEAKTYVUS,
            ),
        }

    def _naryste_su_mokejimu(self, klientas, planas, pradzia, busena):
        pabaiga = pradzia + timedelta(days=planas.trukme_dienomis)
        naryste = Naryste.objects.create(
            klientas=klientas, planas=planas, busena=busena,
            sukurta_at=vietinis_laikas(pradzia, 10),
            galioja_nuo=pradzia, galioja_iki=pabaiga,
        )
        self.operacijos_nr += 1
        Mokejimas.objects.create(
            naryste=naryste, pasirinktas_planas=planas,
            teikejo_operacijos_id=f"TEST-{self.operacijos_nr:05d}",
            paskirtis=Mokejimas.Paskirtis.ISIGIJIMAS, busena=Mokejimas.Busena.SEKMINGAS,
            suma=planas.kaina, trukme_dienomis_pirkimo_metu=planas.trukme_dienomis,
            inicijuota_at=vietinis_laikas(pradzia, 10), patvirtinta_at=vietinis_laikas(pradzia, 10, 1),
        )
        return naryste

    def sukurti_narystes(self):
        N, s = Naryste.Busena, self.siandien
        k, p = self.klientai, self.planai
        self._naryste_su_mokejimu(k["ona"], p["menesio"], s - timedelta(days=10), N.AKTYVI)
        self._naryste_su_mokejimu(k["petras"], p["metinis"], s - timedelta(days=100), N.AKTYVI)
        # Baigiasi po 5 d. – tinka priminimo (DR12) testavimui
        self._naryste_su_mokejimu(k["ieva"], p["menesio"], s - timedelta(days=25), N.AKTYVI)
        # Pasibaigusi narystė – tokiam klientui rezervuoti neleidžiama
        self._naryste_su_mokejimu(k["marius"], p["menesio"], s - timedelta(days=45), N.PASIBAIGUSI)

        # Užsakyta narystė su nesėkmingu mokėjimu (laukiama mokėjimo)
        naryste = Naryste.objects.create(klientas=k["agne"], planas=p["triju"], busena=N.LAUKIAMA_MOKEJIMO)
        self.operacijos_nr += 1
        Mokejimas.objects.create(
            naryste=naryste, pasirinktas_planas=p["triju"],
            teikejo_operacijos_id=f"TEST-{self.operacijos_nr:05d}",
            paskirtis=Mokejimas.Paskirtis.ISIGIJIMAS, busena=Mokejimas.Busena.NESEKMINGAS,
            suma=p["triju"].kaina, trukme_dienomis_pirkimo_metu=p["triju"].trukme_dienomis,
            inicijuota_at=self.dabar - timedelta(hours=2),
        )

        for klientas in self.papildomi:
            planas = self.rng.choice([p["menesio"], p["studentu"], p["triju"]])
            pradzia = s - timedelta(days=self.rng.randint(1, 20))
            self._naryste_su_mokejimu(klientas, planas, pradzia, N.AKTYVI)

    def sukurti_trenerio_laikus(self):
        for diena_nr in range(-7, 15):
            diena = self.siandien + timedelta(days=diena_nr)
            for raktas, intervalai in TRENERIU_LAIKAI.items():
                for dienos, nuo, iki in intervalai:
                    if diena.weekday() in dienos:
                        TrenerioGalimasLaikas.objects.create(
                            treneris=self.treneriai[raktas],
                            pradzia=vietinis_laikas(diena, nuo),
                            pabaiga=vietinis_laikas(diena, iki),
                        )

    def sukurti_treniruotes(self):
        B = Treniruote.Busena
        self.treniruotes = []
        atsaukta_crossfit = False
        for diena_nr in range(-7, 15):
            diena = self.siandien + timedelta(days=diena_nr)
            for pavadinimas, treneris, sale, val, minutes, trukme, limitas, dienos in TRENIRUOCIU_SABLONAI:
                if diena.weekday() not in dienos:
                    continue
                pradzia = vietinis_laikas(diena, val, minutes)
                busena = B.JUODRASTIS if diena_nr > 10 else B.PASKELBTA
                if pavadinimas == "Crossfit" and diena_nr > 0 and not atsaukta_crossfit:
                    busena = B.ATSAUKTA
                    atsaukta_crossfit = True
                treniruote = Treniruote.objects.create(
                    treneris=self.treneriai[treneris], pavadinimas=pavadinimas, sale=sale,
                    pradzia=pradzia, trukme_min=trukme, vietu_limitas=limitas, busena=busena,
                    sukurta_at=self.dabar - timedelta(days=14),
                )
                VeiksmuZurnalas.objects.create(
                    vykdytojas=self.admin, veiksmas=VeiksmuZurnalas.Veiksmas.SUKURTA,
                    objekto_tipas="treniruote", objekto_id=treniruote.pk,
                    veiksmo_laikas=self.dabar - timedelta(days=14),
                )
                if busena == B.ATSAUKTA:
                    VeiksmuZurnalas.objects.create(
                        vykdytojas=self.admin, veiksmas=VeiksmuZurnalas.Veiksmas.ATSAUKTA,
                        objekto_tipas="treniruote", objekto_id=treniruote.pk,
                        veiksmo_laikas=self.dabar - timedelta(days=1),
                    )
                self.treniruotes.append(treniruote)

    def sukurti_rezervacijas(self):
        R, B = Rezervacija.Busena, Treniruote.Busena
        aktyvus_klientai = [self.klientai["ona"], self.klientai["petras"], self.klientai["ieva"], *self.papildomi]
        pilna_sukurta = False

        for treniruote in self.treniruotes:
            if treniruote.busena == B.JUODRASTIS:
                continue
            pilna = (
                not pilna_sukurta
                and treniruote.pavadinimas == "Jėgos treniruotė"
                and treniruote.pradzia > self.dabar
            )
            if pilna:
                # Viena būsima treniruotė be laisvų vietų (DR17 testavimui)
                dalyviai = aktyvus_klientai[: treniruote.vietu_limitas]
                pilna_sukurta = True
            else:
                kiekis = self.rng.randint(0, min(6, treniruote.vietu_limitas - 1))
                dalyviai = self.rng.sample(aktyvus_klientai, kiekis)

            for klientas in dalyviai:
                sukurta = min(treniruote.pradzia - timedelta(days=1), self.dabar - timedelta(hours=1))
                if treniruote.busena == B.ATSAUKTA:
                    Rezervacija.objects.create(
                        klientas=klientas, treniruote=treniruote, busena=R.ATSAUKTA,
                        sukurta_at=sukurta, atsaukta_at=self.dabar - timedelta(days=1),
                        keista_at=self.dabar - timedelta(days=1),
                    )
                else:
                    Rezervacija.objects.create(
                        klientas=klientas, treniruote=treniruote, busena=R.AKTYVI, sukurta_at=sukurta
                    )

        # Kliento pačio atšaukta rezervacija (DR20)
        busima = next(
            t for t in self.treniruotes
            if t.busena == B.PASKELBTA and t.pradzia > self.dabar
            and not t.rezervacijos.filter(klientas=self.klientai["ona"]).exists()
        )
        Rezervacija.objects.create(
            klientas=self.klientai["ona"], treniruote=busima, busena=R.ATSAUKTA,
            sukurta_at=self.dabar - timedelta(days=2), atsaukta_at=self.dabar - timedelta(hours=3),
            keista_at=self.dabar - timedelta(hours=3),
        )

    def sukurti_zetonus(self):
        P = PaskyrosZetonas.Paskirtis
        # Galiojanti nepatvirtintos paskyros patvirtinimo nuoroda (DR2 testavimui)
        self.dariaus_zetonas = zetonai.sukurti_nuorodos_zetona(self.klientai["darius"], P.EL_PASTO_PATVIRTINIMAS, timedelta(hours=24))
        # Panaudotas ir nebegaliojantis atkūrimo žetonas (istorija)
        PaskyrosZetonas.objects.create(
            naudotojas=self.klientai["ona"], paskirtis=P.SLAPTAZODZIO_ATKURIMAS,
            zetono_maisa="0" * 64, galioja_iki=self.dabar - timedelta(days=3),
            panaudota_at=self.dabar - timedelta(days=3, minutes=30),
        )

    # ------------------------------------------------------------------
    def isvesti_santrauka(self):
        self.stdout.write(self.style.SUCCESS("Testiniai duomenys sukurti:"))
        for modelis in (
            Naudotojas, NarystesPlanas, Naryste, Mokejimas, TrenerioGalimasLaikas,
            Treniruote, Rezervacija, VeiksmuZurnalas, PaskyrosZetonas,
        ):
            self.stdout.write(f"  {modelis._meta.db_table:<26} {modelis.objects.count():>4} įr.")
        self.stdout.write("")
        self.stdout.write("Prisijungimo duomenys:")
        self.stdout.write(f"  administratorius  admin@sportoklubas.lt           {ADMIN_SLAPTAZODIS}  (kodas rodomas terminale)")
        self.stdout.write(f"  treneris          jonas.treneris@sportoklubas.lt  {TRENERIO_SLAPTAZODIS}")
        self.stdout.write(f"  klientas          ona@pastas.lt                   {KLIENTO_SLAPTAZODIS}  (aktyvi narystė)")
        self.stdout.write(f"  klientas          marius@pastas.lt                {KLIENTO_SLAPTAZODIS}  (pasibaigusi narystė)")
        self.stdout.write(f"  klientas          darius@pastas.lt                {KLIENTO_SLAPTAZODIS}  (nepatvirtinta paskyra)")
        self.stdout.write("")
        self.stdout.write(f"Dariaus paskyros patvirtinimo nuoroda: http://127.0.0.1:8000/paskyra/patvirtinti/{self.dariaus_zetonas}/")
