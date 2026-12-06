from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bendra.models import VeiksmuZurnalas
from paskyros.models import Naudotojas

from .galiojimas import galiojancios_narystes, tikrinti_narystes
from .models import Mokejimas, Naryste, NarystesPlanas
from .mokejimai import MokejimoRezultatoKlaida, apdoroti_mokejimo_rezultata


class NarystesPlanuTestai(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.administratorius = Naudotojas.objects.create_user(
            "admin@example.com", role=Naudotojas.Role.ADMINISTRATORIUS,
        )
        cls.klientas = Naudotojas.objects.create_user(
            "klientas@example.com", role=Naudotojas.Role.KLIENTAS,
        )

    def test_administratorius_gali_kurti_ir_redaguoti_plana(self):
        self.client.force_login(self.administratorius)
        kurimas = reverse("narystes:plano_kurimas")
        duomenys = {"pavadinimas": "Mėnesinis", "trukme_dienomis": 30, "kaina": "39.00"}

        atsakymas = self.client.post(kurimas, {**duomenys, "trukme_dienomis": 0, "kaina": "-1"})
        self.assertFormError(atsakymas.context["forma"], "kaina", "Kaina turi būti ne mažesnė nei 0 EUR.")
        self.assertIn("trukme_dienomis", atsakymas.context["forma"].errors)
        self.assertFalse(NarystesPlanas.objects.exists())

        self.assertRedirects(self.client.post(kurimas, duomenys), reverse("narystes:index"))
        planas = NarystesPlanas.objects.get()
        redagavimas = reverse("narystes:plano_redagavimas", args=[planas.pk])
        atsakymas = self.client.post(redagavimas, {**duomenys, "pavadinimas": "30 dienų"})
        self.assertRedirects(atsakymas, reverse("narystes:index"))
        planas.refresh_from_db()
        self.assertEqual(planas.pavadinimas, "30 dienų")
        self.assertCountEqual(
            VeiksmuZurnalas.objects.filter(objekto_id=planas.pk).values_list("veiksmas", flat=True),
            [VeiksmuZurnalas.Veiksmas.SUKURTA, VeiksmuZurnalas.Veiksmas.PAKEISTA],
        )

    def test_deaktyvuotas_planas_klientui_nerodomas_ir_naryste_islieka(self):
        planas = NarystesPlanas.objects.create(pavadinimas="Mėnesinis", trukme_dienomis=30, kaina=39)
        pabaiga = timezone.localdate() + timezone.timedelta(days=10)
        naryste = Naryste.objects.create(
            klientas=self.klientas, planas=planas, busena=Naryste.Busena.AKTYVI, galioja_iki=pabaiga,
        )
        deaktyvavimas = reverse("narystes:plano_deaktyvavimas", args=[planas.pk])
        sarasas = reverse("narystes:index")

        self.client.force_login(self.klientas)
        self.assertContains(self.client.get(sarasas), planas.pavadinimas)
        self.assertEqual(self.client.post(deaktyvavimas).status_code, 403)

        self.client.force_login(self.administratorius)
        self.assertEqual(self.client.get(deaktyvavimas).status_code, 405)
        self.assertRedirects(self.client.post(deaktyvavimas), sarasas)
        self.assertRedirects(self.client.post(deaktyvavimas), sarasas)
        self.assertContains(self.client.get(sarasas), "Neaktyvus")
        self.assertEqual(VeiksmuZurnalas.objects.filter(objekto_id=planas.pk).count(), 1)

        self.client.force_login(self.klientas)
        self.assertNotContains(self.client.get(sarasas), planas.pavadinimas)
        naryste.refresh_from_db()
        self.assertEqual(naryste.busena, Naryste.Busena.AKTYVI)
        self.assertEqual(naryste.galioja_iki, pabaiga)


class NarystesIsigijimoTestai(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.klientas = Naudotojas.objects.create_user(
            "klientas@example.com", paskyros_busena=Naudotojas.Busena.PATVIRTINTA,
        )
        cls.kitas_klientas = Naudotojas.objects.create_user(
            "kitas@example.com", paskyros_busena=Naudotojas.Busena.PATVIRTINTA,
        )
        cls.planas = NarystesPlanas.objects.create(pavadinimas="Mėnesinis", trukme_dienomis=30, kaina=39)

    def test_pirkimas_sukuria_viena_laukianti_uzsakyma(self):
        self.client.force_login(self.klientas)
        pirkimas = reverse("narystes:plano_isigijimas", args=[self.planas.pk])
        istorija = reverse("narystes:mano_naryste")
        duomenys = {"kaina": "39.00", "trukme_dienomis": "30"}

        self.assertContains(self.client.get(pirkimas), 'value="39.00"')
        self.assertEqual(self.client.post(pirkimas, {**duomenys, "kaina": "38.00"}).status_code, 200)
        self.assertFalse(Naryste.objects.exists())

        atsakymas = self.client.post(pirkimas, duomenys)
        mokejimo_id = Mokejimas.objects.get().pk
        self.assertRedirects(atsakymas, reverse("narystes:mokejimo_imitacija", args=[mokejimo_id]))
        self.assertRedirects(self.client.post(pirkimas, duomenys), istorija)
        naryste = Naryste.objects.get(klientas=self.klientas)
        self.assertEqual(naryste.busena, Naryste.Busena.LAUKIAMA_MOKEJIMO)
        mokejimas = Mokejimas.objects.get(naryste=naryste)
        self.assertEqual(mokejimas.suma, 39)
        self.assertEqual(mokejimas.trukme_dienomis_pirkimo_metu, 30)
        self.assertContains(self.client.get(istorija), "Inicijuotas")

        self.client.force_login(self.kitas_klientas)
        self.assertNotContains(self.client.get(istorija), self.planas.pavadinimas)

    def test_nepatvirtinta_paskyra_negali_pirkti(self):
        self.klientas.paskyros_busena = Naudotojas.Busena.NEPATVIRTINTA
        self.klientas.save(update_fields=["paskyros_busena"])
        self.client.force_login(self.klientas)
        pirkimas = reverse("narystes:plano_isigijimas", args=[self.planas.pk])
        atsakymas = self.client.post(pirkimas, {"kaina": "39.00", "trukme_dienomis": "30"})
        self.assertRedirects(atsakymas, reverse("paskyros:profilis"))
        self.assertFalse(Naryste.objects.exists())


class MokejimoRezultatoTestai(TestCase):
    def setUp(self):
        self.klientas = Naudotojas.objects.create_user(
            "mokejimas@example.com", paskyros_busena=Naudotojas.Busena.PATVIRTINTA,
        )
        planas = NarystesPlanas.objects.create(pavadinimas="Mėnesinis", trukme_dienomis=30, kaina=39)
        self.naryste = Naryste.objects.create(klientas=self.klientas, planas=planas)
        self.mokejimas = Mokejimas.objects.create(
            naryste=self.naryste, pasirinktas_planas=planas, paskirtis=Mokejimas.Paskirtis.ISIGIJIMAS,
            suma=39, trukme_dienomis_pirkimo_metu=30,
        )

    def test_sekmingas_rezultatas_aktyvuoja_viena_karta(self):
        rez = Mokejimas.Busena.SEKMINGAS
        with self.assertRaises(MokejimoRezultatoKlaida):
            apdoroti_mokejimo_rezultata(self.mokejimas.pk, "op-1", 38, "EUR", rez)
        pirmas = apdoroti_mokejimo_rezultata(self.mokejimas.pk, "op-1", 39, "EUR", rez)
        pakartotas = apdoroti_mokejimo_rezultata(self.mokejimas.pk, "op-1", 39, "EUR", rez)
        self.assertEqual(pirmas.patvirtinta_at, pakartotas.patvirtinta_at)
        self.naryste.refresh_from_db()
        self.assertEqual(self.naryste.busena, Naryste.Busena.AKTYVI)
        self.assertEqual(self.naryste.galioja_iki - self.naryste.galioja_nuo, timezone.timedelta(days=30))

    def test_imitacija_prieinama_tik_savininkui_ir_apdoroja_rezultata(self):
        imitacija = reverse("narystes:mokejimo_imitacija", args=[self.mokejimas.pk])
        kitas = Naudotojas.objects.create_user(
            "kitas@example.com", paskyros_busena=Naudotojas.Busena.PATVIRTINTA,
        )
        self.client.force_login(kitas)
        self.assertEqual(self.client.post(imitacija, {"busena": "sekmingas"}).status_code, 404)

        self.client.force_login(self.klientas)
        istorija = reverse("narystes:mano_naryste")
        self.assertRedirects(self.client.post(imitacija, {"busena": "inicijuotas"}), istorija)
        self.mokejimas.refresh_from_db()
        self.assertEqual(self.mokejimas.busena, Mokejimas.Busena.INICIJUOTAS)
        self.assertRedirects(self.client.post(imitacija, {"busena": "sekmingas"}), istorija)
        self.naryste.refresh_from_db()
        self.assertEqual(self.naryste.busena, Naryste.Busena.AKTYVI)

    def test_pakartoti_galima_tik_po_nesekmes(self):
        self.client.force_login(self.klientas)
        kartoti = reverse("narystes:pakartoti_mokejima", args=[self.naryste.pk])
        self.client.post(kartoti)
        self.assertEqual(self.naryste.mokejimai.count(), 1)

        apdoroti_mokejimo_rezultata(self.mokejimas.pk, "op-2", 39, "EUR", Mokejimas.Busena.NESEKMINGAS)
        self.naryste.refresh_from_db()
        self.assertEqual(self.naryste.busena, Naryste.Busena.LAUKIAMA_MOKEJIMO)
        self.assertIsNone(self.naryste.galioja_iki)
        self.client.post(kartoti)
        self.client.post(kartoti)
        naujas = self.naryste.mokejimai.get(busena=Mokejimas.Busena.INICIJUOTAS)
        self.assertEqual(naujas.suma, 39)
        self.assertEqual(self.naryste.mokejimai.count(), 2)


class NarystesPratesimoTestai(TestCase):
    def setUp(self):
        self.klientas = Naudotojas.objects.create_user(
            "pratesimas@example.com", paskyros_busena=Naudotojas.Busena.PATVIRTINTA,
        )
        self.planas = NarystesPlanas.objects.create(pavadinimas="Mėnesinis", trukme_dienomis=30, kaina=39)
        self.kitas_planas = NarystesPlanas.objects.create(pavadinimas="Savaitinis", trukme_dienomis=7, kaina=12)
        self.siandien = timezone.localdate()
        self.pradzia = self.siandien - timezone.timedelta(days=20)
        self.pabaiga = self.siandien + timezone.timedelta(days=10)
        self.naryste = Naryste.objects.create(
            klientas=self.klientas, planas=self.planas, busena=Naryste.Busena.AKTYVI,
            galioja_nuo=self.pradzia, galioja_iki=self.pabaiga, priminimas_issiustas_at=timezone.now(),
        )
        self.client.force_login(self.klientas)

    def test_galiojanti_naryste_pratesiama_nuo_pabaigos_tik_tuo_paciu_planu(self):
        pasirinkimas = reverse("narystes:narystes_pratesimas", args=[self.naryste.pk])
        self.assertNotContains(self.client.get(pasirinkimas), self.kitas_planas.pavadinimas)
        netinkamas = reverse("narystes:pratesimo_patvirtinimas", args=[self.naryste.pk, self.kitas_planas.pk])
        self.assertEqual(self.client.post(netinkamas, {"kaina": "12.00", "trukme_dienomis": "7"}).status_code, 404)
        patvirtinimas = reverse("narystes:pratesimo_patvirtinimas", args=[self.naryste.pk, self.planas.pk])
        duomenys = {"kaina": "39.00", "trukme_dienomis": "30"}
        pirmas = self.client.post(patvirtinimas, duomenys)
        mokejimas = self.naryste.mokejimai.get()
        imitacija = reverse("narystes:mokejimo_imitacija", args=[mokejimas.pk])
        self.assertRedirects(pirmas, imitacija)
        self.client.post(patvirtinimas, duomenys)
        self.assertEqual(self.naryste.mokejimai.count(), 1)

        self.client.post(imitacija, {"busena": "inicijuotas"})
        self.naryste.refresh_from_db()
        self.assertEqual(self.naryste.galioja_iki, self.pabaiga)
        self.client.post(imitacija, {"busena": "sekmingas"})
        self.client.post(imitacija, {"busena": "sekmingas"})
        self.naryste.refresh_from_db()
        self.assertEqual(self.naryste.galioja_nuo, self.pradzia)
        self.assertEqual(self.naryste.galioja_iki, self.pabaiga + timezone.timedelta(days=30))
        self.assertIsNone(self.naryste.priminimas_issiustas_at)

    def test_pasibaigusia_naryste_galima_pratesti_kitu_planu(self):
        pabaiga = self.siandien - timezone.timedelta(days=1)
        self.naryste.galioja_iki = pabaiga
        self.naryste.busena = Naryste.Busena.PASIBAIGUSI
        self.naryste.save(update_fields=["galioja_iki", "busena"])
        patvirtinimas = reverse("narystes:pratesimo_patvirtinimas", args=[self.naryste.pk, self.kitas_planas.pk])
        duomenys = {"kaina": "12.00", "trukme_dienomis": "7"}
        pirmas = self.client.post(patvirtinimas, duomenys)
        self.client.post(pirmas.url, {"busena": "nesekmingas"})
        self.naryste.refresh_from_db()
        self.assertEqual(self.naryste.galioja_iki, pabaiga)
        self.assertEqual(self.naryste.planas, self.planas)

        antras = self.client.post(patvirtinimas, duomenys)
        self.client.post(antras.url, {"busena": "sekmingas"})
        self.naryste.refresh_from_db()
        self.assertEqual(self.naryste.planas, self.kitas_planas)
        self.assertEqual(self.naryste.busena, Naryste.Busena.AKTYVI)
        self.assertEqual(self.naryste.galioja_nuo, self.siandien)
        self.assertEqual(self.naryste.galioja_iki, self.siandien + timezone.timedelta(days=7))


class NarystesGaliojimoTestai(TestCase):
    def setUp(self):
        self.data = timezone.localdate()
        self.klientas = Naudotojas.objects.create_user("priminimai@example.com")
        self.planas = NarystesPlanas.objects.create(pavadinimas="Mėnesinis", trukme_dienomis=30, kaina=39)

    def naryste(self, dienos):
        return Naryste.objects.create(
            klientas=self.klientas,
            planas=self.planas,
            busena=Naryste.Busena.AKTYVI,
            galioja_nuo=self.data - timezone.timedelta(days=20),
            galioja_iki=self.data + timezone.timedelta(days=dienos),
        )

    def test_komanda_pazymi_pasibaigusia_ir_viena_karta_primena(self):
        pasibaigusi = self.naryste(-1)
        paskutine_diena = self.naryste(0)
        primintina = self.naryste(7)
        per_anksti = self.naryste(8)
        per_velai = self.naryste(6)

        call_command("tikrinti_narystes", stdout=StringIO())
        call_command("tikrinti_narystes", stdout=StringIO())
        pasibaigusi.refresh_from_db()
        paskutine_diena.refresh_from_db()
        primintina.refresh_from_db()
        per_anksti.refresh_from_db()
        per_velai.refresh_from_db()
        self.assertEqual(pasibaigusi.busena, Naryste.Busena.PASIBAIGUSI)
        self.assertEqual(paskutine_diena.busena, Naryste.Busena.AKTYVI)
        self.assertIsNotNone(primintina.priminimas_issiustas_at)
        self.assertIsNone(per_anksti.priminimas_issiustas_at)
        self.assertIsNone(per_velai.priminimas_issiustas_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.klientas.el_pastas])
        self.assertIn(f"{primintina.galioja_iki:%Y-%m-%d}", mail.outbox[0].body)
        self.assertTrue(galiojancios_narystes(self.klientas, self.data).filter(pk=paskutine_diena.pk).exists())
        rytoj = self.data + timezone.timedelta(days=1)
        self.assertFalse(galiojancios_narystes(self.klientas, rytoj).filter(pk=paskutine_diena.pk).exists())

    def test_nepavykusi_priminima_galima_pakartoti_ta_pacia_diena(self):
        primintina = self.naryste(7)
        with patch("narystes.galiojimas.siusti_narystes_priminima", return_value=False):
            self.assertEqual(tikrinti_narystes(self.data), (0, 0, 1))
        primintina.refresh_from_db()
        self.assertIsNone(primintina.priminimas_issiustas_at)
        self.assertEqual(tikrinti_narystes(self.data), (0, 1, 0))
