"""ISPK reikalavimais grindžiami testai. TA numeriai iš bendro Word plano.
Faktinė būsena nustatoma tik paleidus testus projekto testavimo aplinkoje.
"""
from datetime import timedelta
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija
from tvarkarastis.models import Treniruote, TrenerioGalimasLaikas

from .pagalbiniai import Duomenys


class TvarkarascioPerziurosTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()
        self.prisijungti(self.a)

    def test_ta42_kliento_tvarkarastis_ir_filtrai(self):
        self.treniruote('Juodraštis', busena=Treniruote.Busena.JUODRASTIS)
        self.treniruote('Atšaukta', busena=Treniruote.Busena.ATSAUKTA)
        self.treniruote('Praeitis', dienos=-1)
        kita = self.treniruote('Pilates', dienos=4)
        kitas_treneris = self.naudotojas('kitas', Naudotojas.Role.TRENERIS)
        kita.treneris = kitas_treneris
        kita.save(update_fields=['treneris'])
        Rezervacija.objects.create(klientas=self.b, treniruote=self.t)
        Rezervacija.objects.create(klientas=self.a, treniruote=self.t,
                                   busena=Rezervacija.Busena.ATSAUKTA)
        url = reverse('rezervacijos:index')
        ats = self.client.get(url)
        self.assertEqual(ats.status_code, 200)
        self.assertCountEqual([t.pk for t in ats.context['treniruotes']], [self.t.pk, kita.pk])
        self.assertEqual(next(t for t in ats.context['treniruotes'] if t.pk == self.t.pk).laisvos_vietos, 1)
        for filtrai in ({'pavadinimas': 'Joga'}, {'treneris': self.treneris.pk},
                       {'nuo': timezone.localdate(self.t.pradzia).isoformat(),
                        'iki': timezone.localdate(self.t.pradzia).isoformat()}):
            with self.subTest(filtrai=filtrai):
                ats = self.client.get(url, filtrai)
                self.assertEqual([t.pk for t in ats.context['treniruotes']], [self.t.pk])


class TvarkarascioVientisumoTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()

    def test_ta51_neigiamas_ar_nulinis_laiko_intervalas_db(self):
        for minut in [-60, 0]:
            with self.subTest(minut=minut):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    TrenerioGalimasLaikas.objects.create(treneris=self.treneris,
                        pradzia=self.dabar, pabaiga=self.dabar+timedelta(minutes=minut))

    def test_ta53_neigiami_ir_nuliniai_treniruotes_parametrai_db(self):
        for laukas in ['vietu_limitas', 'trukme_min']:
            with self.subTest(laukas=laukas):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    Treniruote.objects.filter(pk=self.t.pk).update(**{laukas: 0})

    def test_ta56_treniruote_su_istorija_apsaugota(self):
        Rezervacija.objects.create(klientas=self.a, treniruote=self.t,
                                   busena=Rezervacija.Busena.ATSAUKTA)
        with self.assertRaises(ProtectedError):
            self.t.delete()
        self.assertTrue(Treniruote.objects.filter(pk=self.t.pk).exists())

    def test_ta56_treniruote_be_rezervaciju_istorijos_salinama_db(self):
        pk=self.t.pk
        self.t.delete()
        self.assertFalse(Treniruote.objects.filter(pk=pk).exists())
