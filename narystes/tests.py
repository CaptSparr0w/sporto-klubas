from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bendra.models import VeiksmuZurnalas
from paskyros.models import Naudotojas

from .models import Mokejimas, Naryste, NarystesPlanas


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

        self.assertRedirects(self.client.post(pirkimas, duomenys), istorija)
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
