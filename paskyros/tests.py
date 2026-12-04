"""
Automatiniai 1 žmogaus funkcionalumo testai (DR1–DR5, NR28–NR30).

Paleidimas:  python manage.py test paskyros
Testai naudoja atskirą laikiną duomenų bazę, laiškai nesiunčiami, o kaupiami mail.outbox.
"""
import re
from datetime import timedelta

from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bendra.models import VeiksmuZurnalas

from .models import Naudotojas, PaskyrosZetonas

SLAPTAZODIS = "Stiprus-Slapt4zodis"


def nuoroda_is_laisko(laiskas):
    return re.search(r"http://testserver(/\S+)", laiskas.body).group(1)


def sukurti(el_pastas, role=Naudotojas.Role.KLIENTAS, busena=Naudotojas.Busena.PATVIRTINTA):
    return Naudotojas.objects.create_user(
        el_pastas, SLAPTAZODIS, vardas="Testas", pavarde="Testauskas", role=role, paskyros_busena=busena
    )


class RegistracijosTestai(TestCase):
    """DR1, DR2"""

    duomenys = {
        "vardas": "Ona",
        "pavarde": "Onaitė",
        "el_pastas": "Ona@Pastas.lt",
        "telefonas": "+37060000000",
        "gimimo_data": "2000-05-01",
        "slaptazodis1": SLAPTAZODIS,
        "slaptazodis2": SLAPTAZODIS,
        "sutikimas": "on",
    }

    def test_registracija_sukuria_nepatvirtinta_paskyra_ir_issiuncia_laiska(self):
        atsakymas = self.client.post(reverse("paskyros:registracija"), self.duomenys)
        self.assertRedirects(atsakymas, reverse("paskyros:prisijungimas"))

        naudotojas = Naudotojas.objects.get(el_pastas="ona@pastas.lt")
        self.assertEqual(naudotojas.role, Naudotojas.Role.KLIENTAS)
        self.assertEqual(naudotojas.paskyros_busena, Naudotojas.Busena.NEPATVIRTINTA)
        self.assertIsNotNone(naudotojas.sutikimas_at)
        # Slaptažodis saugomas tik maišos pavidalu
        self.assertNotEqual(naudotojas.password, SLAPTAZODIS)
        self.assertTrue(naudotojas.password.startswith("pbkdf2_sha256$"))
        self.assertEqual(len(mail.outbox), 1)

    def test_el_pastas_turi_buti_unikalus(self):
        sukurti("ona@pastas.lt")
        atsakymas = self.client.post(reverse("paskyros:registracija"), self.duomenys)
        self.assertEqual(atsakymas.status_code, 200)
        self.assertEqual(Naudotojas.objects.count(), 1)

    def test_per_trumpas_slaptazodis_atmetamas(self):
        duomenys = {**self.duomenys, "slaptazodis1": "Ab1!", "slaptazodis2": "Ab1!"}
        atsakymas = self.client.post(reverse("paskyros:registracija"), duomenys)
        self.assertFalse(Naudotojas.objects.exists())
        # NR01: klaidos pranešimas lietuvių kalba
        self.assertContains(atsakymas, "Slaptažodis per trumpas")

    def test_be_sutikimo_registruotis_negalima(self):
        duomenys = {k: v for k, v in self.duomenys.items() if k != "sutikimas"}
        self.client.post(reverse("paskyros:registracija"), duomenys)
        self.assertFalse(Naudotojas.objects.exists())

    def test_neteisingas_telefonas_atmetamas(self):
        duomenys = {**self.duomenys, "telefonas": "test"}
        self.client.post(reverse("paskyros:registracija"), duomenys)
        self.assertFalse(Naudotojas.objects.exists())

    def test_patvirtinimo_nuoroda_aktyvuoja_paskyra_ir_yra_vienkartine(self):
        self.client.post(reverse("paskyros:registracija"), self.duomenys)
        nuoroda = nuoroda_is_laisko(mail.outbox[0])

        self.client.get(nuoroda)
        naudotojas = Naudotojas.objects.get(el_pastas="ona@pastas.lt")
        self.assertEqual(naudotojas.paskyros_busena, Naudotojas.Busena.PATVIRTINTA)
        self.assertIsNotNone(naudotojas.patvirtinta_at)

        self.assertEqual(self.client.get(nuoroda).status_code, 400)

    def test_pasibaigusi_patvirtinimo_nuoroda_negalioja(self):
        self.client.post(reverse("paskyros:registracija"), self.duomenys)
        PaskyrosZetonas.objects.update(galioja_iki=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.get(nuoroda_is_laisko(mail.outbox[0])).status_code, 400)


class PrisijungimoTestai(TestCase):
    """DR3, NR29, NR30"""

    def prisijungti(self, el_pastas, slaptazodis=SLAPTAZODIS):
        return self.client.post(
            reverse("paskyros:prisijungimas"), {"el_pastas": el_pastas, "slaptazodis": slaptazodis}
        )

    def test_klientas_nukreipiamas_i_savo_pradzia(self):
        sukurti("klientas@pastas.lt")
        atsakymas = self.prisijungti("Klientas@Pastas.lt")
        self.assertRedirects(atsakymas, reverse("bendra:pradzia"), target_status_code=302)
        self.assertRedirects(self.client.get(reverse("bendra:pradzia")), reverse("bendra:kliento_pradzia"))

    def test_po_5_nesekmingu_bandymu_prisijungimas_blokuojamas(self):
        naudotojas = sukurti("klientas@pastas.lt")
        for _ in range(5):
            self.prisijungti("klientas@pastas.lt", "neteisingas")
        naudotojas.refresh_from_db()
        self.assertTrue(naudotojas.laikinai_uzblokuota())

        # Net su teisingu slaptažodžiu prisijungti neleidžiama
        atsakymas = self.prisijungti("klientas@pastas.lt")
        self.assertEqual(atsakymas.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_pasibaigus_blokavimui_galima_prisijungti(self):
        naudotojas = sukurti("klientas@pastas.lt")
        naudotojas.blokuota_iki = timezone.now() - timedelta(minutes=1)
        naudotojas.save()
        self.prisijungti("klientas@pastas.lt")
        self.assertIn("_auth_user_id", self.client.session)

    def test_deaktyvuota_paskyra_prisijungti_negali(self):
        sukurti("klientas@pastas.lt", busena=Naudotojas.Busena.DEAKTYVUOTA)
        self.prisijungti("klientas@pastas.lt")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_administratoriui_reikalingas_kodas(self):
        sukurti("admin@pastas.lt", role=Naudotojas.Role.ADMINISTRATORIUS)
        atsakymas = self.prisijungti("admin@pastas.lt")
        self.assertRedirects(atsakymas, reverse("paskyros:admin_kodas"))
        self.assertNotIn("_auth_user_id", self.client.session)

        kodas = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        self.client.post(reverse("paskyros:admin_kodas"), {"kodas": kodas})
        self.assertIn("_auth_user_id", self.client.session)

    def test_neteisingas_administratoriaus_kodas_atmetamas(self):
        sukurti("admin@pastas.lt", role=Naudotojas.Role.ADMINISTRATORIUS)
        self.prisijungti("admin@pastas.lt")
        kodas = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        neteisingas = f"{(int(kodas) + 1) % 1_000_000:06d}"
        self.client.post(reverse("paskyros:admin_kodas"), {"kodas": neteisingas})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_django_admin_neapeina_kodo(self):
        atsakymas = self.client.get("/django-admin/")
        self.assertEqual(atsakymas.status_code, 302)
        atsakymas = self.client.get(atsakymas["Location"])
        self.assertEqual(atsakymas.status_code, 302)
        self.assertTrue(atsakymas["Location"].startswith(reverse("paskyros:prisijungimas")))


class SlaptazodzioAtkurimoTestai(TestCase):
    """DR4"""

    def test_pranesimas_vienodas_nepriklausomai_nuo_el_pasto(self):
        sukurti("yra@pastas.lt")
        a1 = self.client.post(reverse("paskyros:slaptazodzio_priminimas"), {"el_pastas": "yra@pastas.lt"}, follow=True)
        a2 = self.client.post(reverse("paskyros:slaptazodzio_priminimas"), {"el_pastas": "nera@pastas.lt"}, follow=True)
        self.assertEqual(
            [str(m) for m in a1.context["messages"]], [str(m) for m in a2.context["messages"]]
        )
        self.assertEqual(len(mail.outbox), 1)

    def test_nuoroda_pakeicia_slaptazodi_ir_yra_vienkartine(self):
        naudotojas = sukurti("yra@pastas.lt")
        self.client.post(reverse("paskyros:slaptazodzio_priminimas"), {"el_pastas": "yra@pastas.lt"})
        nuoroda = nuoroda_is_laisko(mail.outbox[0])

        naujas = "Naujas-Slapt4zodis"
        self.client.post(nuoroda, {"slaptazodis1": naujas, "slaptazodis2": naujas})
        naudotojas.refresh_from_db()
        self.assertTrue(naudotojas.check_password(naujas))
        self.assertIsNotNone(naudotojas.slaptazodis_keistas_at)

        self.assertEqual(self.client.get(nuoroda).status_code, 400)

    def test_atkurimo_nuoroda_galioja_1_val(self):
        sukurti("yra@pastas.lt")
        self.client.post(reverse("paskyros:slaptazodzio_priminimas"), {"el_pastas": "yra@pastas.lt"})
        zetonas = PaskyrosZetonas.objects.get()
        likes = zetonas.galioja_iki - timezone.now()
        self.assertTrue(timedelta(minutes=59) < likes <= timedelta(minutes=60))


class RoliuIrProfilioTestai(TestCase):
    """DR5, NR28"""

    def setUp(self):
        self.klientas = sukurti("klientas@pastas.lt")
        self.treneris = sukurti("treneris@pastas.lt", role=Naudotojas.Role.TRENERIS)
        self.admin = sukurti("admin@pastas.lt", role=Naudotojas.Role.ADMINISTRATORIUS)

    def test_neprisijunges_nukreipiamas_prisijungti(self):
        atsakymas = self.client.get(reverse("paskyros:naudotoju_sarasas"))
        self.assertEqual(atsakymas.status_code, 302)
        self.assertIn(reverse("paskyros:prisijungimas"), atsakymas["Location"])

    def test_klientas_ir_treneris_negali_administruoti_naudotoju(self):
        for naudotojas in (self.klientas, self.treneris):
            self.client.force_login(naudotojas)
            self.assertEqual(self.client.get(reverse("paskyros:naudotoju_sarasas")).status_code, 403)
            self.assertEqual(self.client.get(reverse("bendra:administratoriaus_pradzia")).status_code, 403)

    def test_klientas_nepasiekia_trenerio_lango(self):
        self.client.force_login(self.klientas)
        self.assertEqual(self.client.get(reverse("bendra:trenerio_pradzia")).status_code, 403)

    def test_administratorius_mato_naudotojus_ir_gali_sukurti_treneri(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("paskyros:naudotoju_sarasas")).status_code, 200)
        self.client.post(
            reverse("paskyros:naudotojo_kurimas"),
            {
                "vardas": "Naujas",
                "pavarde": "Treneris",
                "el_pastas": "naujas@pastas.lt",
                "role": Naudotojas.Role.TRENERIS,
                "paskyros_busena": Naudotojas.Busena.PATVIRTINTA,
                "slaptazodis1": SLAPTAZODIS,
                "slaptazodis2": SLAPTAZODIS,
            },
        )
        naujas = Naudotojas.objects.get(el_pastas="naujas@pastas.lt")
        self.assertEqual(naujas.role, Naudotojas.Role.TRENERIS)
        # NR30: administratoriaus pakeitimai registruojami žurnale
        self.assertTrue(
            VeiksmuZurnalas.objects.filter(vykdytojas=self.admin, objekto_tipas="naudotojas", objekto_id=naujas.pk).exists()
        )

    def test_administratorius_negali_atimti_savo_teisiu(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("paskyros:naudotojo_redagavimas", args=[self.admin.pk]),
            {
                "vardas": "Testas",
                "pavarde": "Testauskas",
                "el_pastas": "admin@pastas.lt",
                "role": Naudotojas.Role.KLIENTAS,
                "paskyros_busena": Naudotojas.Busena.PATVIRTINTA,
            },
        )
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, Naudotojas.Role.ADMINISTRATORIUS)

    def test_klientas_redaguoja_savo_profili(self):
        self.client.force_login(self.klientas)
        self.client.post(reverse("paskyros:profilis"), {"vardas": "Pakeistas", "pavarde": "Vardas", "telefonas": "+37061111111"})
        self.klientas.refresh_from_db()
        self.assertEqual(self.klientas.vardas, "Pakeistas")
        self.assertIsNotNone(self.klientas.profilis_keistas_at)

    def test_profilyje_negalima_pakeisti_roles(self):
        self.client.force_login(self.klientas)
        self.client.post(
            reverse("paskyros:profilis"),
            {"vardas": "Testas", "pavarde": "Testauskas", "telefonas": "", "role": Naudotojas.Role.ADMINISTRATORIUS},
        )
        self.klientas.refresh_from_db()
        self.assertEqual(self.klientas.role, Naudotojas.Role.KLIENTAS)
