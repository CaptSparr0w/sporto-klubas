"""ISPK reikalavimais grindžiami testai. TA numeriai iš bendro Word plano.
Faktinė būsena nustatoma tik paleidus testus projekto testavimo aplinkoje.
"""
from django.test import TestCase
from django.urls import reverse
from rezervacijos.models import Rezervacija

from .pagalbiniai import Duomenys


class PrieigosTeisiuTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()
        self.prisijungti(self.a)

    def test_ta33_svecio_trenerio_ir_kliento_prieigos(self):
        admin_url = reverse('rezervacijos:admin_sukurti')
        self.client.logout()
        self.assertEqual(self.client.post(self.rezervavimo_url()).status_code, 302)
        self.prisijungti(self.treneris)
        self.assertEqual(self.client.post(self.rezervavimo_url()).status_code, 403)
        self.assertEqual(self.client.get(admin_url).status_code, 403)
        self.prisijungti(self.a)
        self.assertEqual(self.client.post(admin_url, {'klientas': self.b.pk,
                         'treniruote': self.t.pk}).status_code, 403)
        self.assertFalse(Rezervacija.objects.exists())

    def test_ta33_svetimo_profilio_ir_narystes_redagavimas(self):
        from narystes.models import Naryste
        n = Naryste.objects.get(klientas=self.b)
        vardas = self.b.vardas
        ats = self.client.post(reverse('paskyros:naudotojo_redagavimas', args=[self.b.pk]), {'vardas':'Pakeista'})
        self.assertEqual(ats.status_code, 403)
        self.b.refresh_from_db(); self.assertEqual(self.b.vardas, vardas)
        ats = self.client.post(reverse('narystes:narystes_pratesimas', args=[n.pk]))
        self.assertEqual(ats.status_code, 404)
        self.assertFalse(n.mokejimai.exists())

    def test_ta33_narystes_planu_valdymas_pagal_role(self):
        from narystes.models import NarystesPlanas
        url = reverse('narystes:plano_deaktyvavimas', args=[self.planas.pk])
        for u in (self.a, self.treneris):
            with self.subTest(role=u.role):
                self.client.force_login(u)
                self.assertEqual(self.client.post(url).status_code, 403)
                self.planas.refresh_from_db()
                self.assertEqual(self.planas.busena, NarystesPlanas.Busena.AKTYVUS)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.planas.refresh_from_db()
        self.assertEqual(self.planas.busena, NarystesPlanas.Busena.NEAKTYVUS)
