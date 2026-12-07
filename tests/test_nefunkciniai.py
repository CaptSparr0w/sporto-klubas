"""ISPK reikalavimais grindžiami testai. TA numeriai iš bendro Word plano.
Faktinė būsena nustatoma tik paleidus testus projekto testavimo aplinkoje.
"""
from unittest.mock import patch
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija

from .pagalbiniai import Duomenys


class RezervavimoAtsparumoTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()
        self.prisijungti(self.a)

    def test_ta67_rezervavimo_transakcijos_klaida(self):
        self.client.raise_request_exception = False
        with patch('rezervacijos.views.Rezervacija.objects.create', side_effect=IntegrityError('testinė klaida')) as klaida:
            ats = self.client.post(self.rezervavimo_url())
        klaida.assert_called_once()
        self.assertFalse(self.aktyvios().exists())
        self.assertIsNone(ats.exc_info, f'NR08–NR10: neapdorota DB išimtis (HTTP {ats.status_code})')
        self.assertLess(ats.status_code, 500, 'Klaida turi būti apdorota ir paaiškinta naudotojui')


class DuomenuVientisumoTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()

    def test_ta66_unikalus_el_pastas(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Naudotojas.objects.create_user(self.a.el_pastas, 'Testinis!123456', vardas='Dublis', pavarde='Testas')

    def test_ta66_neegzistuojantis_isorinis_raktas(self):
        # check_constraints būtinas ir DB, kurios FK tikrina transakcijos pabaigoje.
        neegzistuojantis = max(Naudotojas.objects.values_list('pk', flat=True))+1000
        with self.assertRaises(IntegrityError), transaction.atomic():
            Rezervacija.objects.create(klientas_id=neegzistuojantis, treniruote=self.t)
            connection.check_constraints(table_names=[Rezervacija._meta.db_table])
        self.assertFalse(Rezervacija.objects.exists())

    def test_ta66_paieskos_ivestis_nelaikoma_sql(self):
        from django.urls import reverse
        self.prisijungti(self.admin)
        kiek=Naudotojas.objects.count()
        ats=self.client.get(reverse('paskyros:naudotoju_sarasas'),{'q':"' OR 1=1 --"})
        self.assertEqual(ats.status_code,200)
        self.assertEqual(len(ats.context['puslapis'].object_list),0)
        self.assertEqual(Naudotojas.objects.count(),kiek)

    def test_ta66_pagrindiniu_modeliu_lenteles_ir_pirminiai_raktai(self):
        from django.apps import apps
        modeliai=[apps.get_model(a,m) for a,m in [('paskyros','Naudotojas'),('narystes','Naryste'),('narystes','NarystesPlanas'),('narystes','Mokejimas'),('tvarkarastis','Treniruote'),('tvarkarastis','TrenerioGalimasLaikas'),('rezervacijos','Rezervacija')]]
        tables=connection.introspection.table_names()
        with connection.cursor() as c:
            for m in modeliai:
                with self.subTest(model=m.__name__):
                    self.assertIn(m._meta.db_table,tables)
                    constraints=connection.introspection.get_constraints(c,m._meta.db_table)
                    self.assertTrue(any(v['primary_key'] and m._meta.pk.column in v['columns'] for v in constraints.values()))
                    for f in m._meta.fields:
                        if f.many_to_one:
                            self.assertTrue(any(v.get('foreign_key') and f.column in v['columns'] for v in constraints.values()),f.name)

    def test_ta62_kalbos_ir_laiko_juostos_nustatymai(self):
        from django.conf import settings
        self.assertEqual(settings.LANGUAGE_CODE,'lt')
        self.assertEqual(settings.TIME_ZONE,'Europe/Vilnius')
        self.assertTrue(settings.USE_TZ)
