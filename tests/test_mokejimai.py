"""TA-38–41, TA-60/61: mokėjimų imitacijos ir MySQL integraciniai testai."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from django.core import mail
from django.db import IntegrityError, connection, connections, close_old_connections
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from narystes.models import Mokejimas, Naryste
from narystes.mokejimai import MokejimoRezultatoKlaida, apdoroti_mokejimo_rezultata
from .pagalbiniai import Duomenys

class MokejimoDuomenys(Duomenys):
    def paruosti_mokejima(self, pratesimas=False):
        self.paruosti()
        if pratesimas:
            self.n = Naryste.objects.get(klientas=self.a)
        else:
            self.a.narystes.all().delete()
            self.n = Naryste.objects.create(klientas=self.a,planas=self.planas)
        self.m = Mokejimas.objects.create(naryste=self.n,pasirinktas_planas=self.planas,
            paskirtis=Mokejimas.Paskirtis.PRATESIMAS if pratesimas else Mokejimas.Paskirtis.ISIGIJIMAS,
            suma=39,valiuta='EUR',trukme_dienomis_pirkimo_metu=30)

    def rezultatas(self, op='op-test', suma=39, valiuta='EUR', busena=Mokejimas.Busena.SEKMINGAS):
        return apdoroti_mokejimo_rezultata(self.m.pk,op,suma,valiuta,busena)

    def mokejimo_url(self):
        return reverse('narystes:mokejimo_imitacija',args=[self.m.pk])

class MokejimuTestai(MokejimoDuomenys,TestCase):
    def setUp(self):
        self.paruosti_mokejima()
        self.prisijungti(self.a)

    def test_ta38_laukimas_neleidzia_naujo_bandymo_veliau_sekme(self):
        url=reverse('narystes:pakartoti_mokejima',args=[self.n.pk])
        self.client.post(self.mokejimo_url(),{'busena':Mokejimas.Busena.INICIJUOTAS})
        self.client.post(url)
        self.assertEqual(self.n.mokejimai.count(),1)
        self.n.refresh_from_db(); self.assertIsNone(self.n.galioja_iki)
        self.assertEqual(self.n.busena,Naryste.Busena.LAUKIAMA_MOKEJIMO)
        self.client.post(self.mokejimo_url(),{'busena':Mokejimas.Busena.SEKMINGAS})
        self.n.refresh_from_db(); self.m.refresh_from_db()
        self.assertEqual(self.m.busena,Mokejimas.Busena.SEKMINGAS)
        self.assertEqual(self.n.busena,Naryste.Busena.AKTYVI)
        self.assertEqual(self.n.galioja_iki,timezone.localdate()+timedelta(days=30))

    def test_ta38_nesekme_ir_pakartotinis_bandymas(self):
        self.client.post(self.mokejimo_url(),{'busena':Mokejimas.Busena.NESEKMINGAS})
        self.n.refresh_from_db(); self.m.refresh_from_db()
        self.assertEqual(self.m.busena,Mokejimas.Busena.NESEKMINGAS)
        self.assertIsNone(self.n.galioja_iki)
        self.client.post(reverse('narystes:pakartoti_mokejima',args=[self.n.pk]))
        naujas=self.n.mokejimai.get(busena=Mokejimas.Busena.INICIJUOTAS)
        self.assertNotEqual(naujas.pk,self.m.pk)
        self.client.post(reverse('narystes:mokejimo_imitacija',args=[naujas.pk]),{'busena':Mokejimas.Busena.SEKMINGAS})
        self.n.refresh_from_db(); self.assertEqual(self.n.busena,Naryste.Busena.AKTYVI)
        self.assertEqual(self.n.mokejimai.count(),2)

    def test_ta39_neteisinga_suma_valiuta_ar_operacijos_id(self):
        for op,suma,valiuta in [('blogas-suma',38,'EUR'),('blogas-valiuta',39,'USD'),('',39,'EUR')]:
            with self.subTest(op=op):
                with self.assertRaises(MokejimoRezultatoKlaida):
                    self.rezultatas(op,suma,valiuta)
                self.n.refresh_from_db(); self.m.refresh_from_db()
                self.assertIsNone(self.n.galioja_iki)
                self.assertEqual(self.m.busena,Mokejimas.Busena.INICIJUOTAS)
        # Ši funkcija apdoroja jau autentifikuotą rezultatą. Parašo autentifikavimas čia netestuojamas.

    def test_ta39_neegzistuojantis_mokejimo_id(self):
        missing=max(Mokejimas.objects.values_list('pk',flat=True))+1000
        with self.assertRaises((Mokejimas.DoesNotExist,MokejimoRezultatoKlaida)):
            apdoroti_mokejimo_rezultata(missing,'op-nezinomas',39,'EUR',Mokejimas.Busena.SEKMINGAS)
        self.n.refresh_from_db(); self.assertIsNone(self.n.galioja_iki)

    def test_ta40_kitas_operacijos_id_neatnaujina_apmoketo_uzsakymo(self):
        self.rezultatas('pirmas'); self.n.refresh_from_db()
        iki=self.n.galioja_iki
        self.rezultatas('pirmas')
        with self.assertRaises(MokejimoRezultatoKlaida):
            self.rezultatas('antras')
        self.n.refresh_from_db(); self.m.refresh_from_db()
        self.assertEqual(self.n.galioja_iki,iki)
        self.assertEqual(self.m.teikejo_operacijos_id,'pirmas')

    def test_ta41_klaida_po_mokejimo_iraso_atkuria_visus_duomenis(self):
        with patch.object(Naryste,'save',side_effect=IntegrityError('Imituota narystės išsaugojimo klaida')):
            with self.assertRaises(IntegrityError):
                self.rezultatas()
        self.m.refresh_from_db(); self.n.refresh_from_db()
        self.assertEqual(self.m.busena,Mokejimas.Busena.INICIJUOTAS)
        self.assertIsNone(self.m.teikejo_operacijos_id)
        self.assertIsNone(self.m.patvirtinta_at)
        self.assertEqual(self.n.busena,Naryste.Busena.LAUKIAMA_MOKEJIMO)
        self.assertIsNone(self.n.galioja_iki)

    def test_ta41_klaida_mokejimo_lange_negrazina_500(self):
        self.client.raise_request_exception=False
        with patch.object(Naryste,'save',side_effect=IntegrityError('Imituota DB klaida')) as klaida:
            ats=self.client.post(self.mokejimo_url(),{'busena':Mokejimas.Busena.SEKMINGAS})
        klaida.assert_called_once()
        self.n.refresh_from_db(); self.m.refresh_from_db()
        self.assertEqual(self.m.busena,Mokejimas.Busena.INICIJUOTAS)
        self.assertIsNone(self.n.galioja_iki)
        self.assertIsNone(ats.exc_info, f'NR08–NR10: neapdorota DB išimtis (HTTP {ats.status_code})')
        self.assertLess(ats.status_code,500,'Klaida turi būti apdorota naudotojo sąsajoje')

    def test_ta60_pirkejas_informuojamas_apie_sekme_ir_laukima(self):
        for busena,tekstas in [(Mokejimas.Busena.INICIJUOTAS,'laukia'),(Mokejimas.Busena.SEKMINGAS,'aktyvuota')]:
            with self.subTest(busena=busena):
                ats=self.client.post(self.mokejimo_url(),{'busena':busena},follow=True)
                self.assertEqual(ats.status_code,200)
                self.assertTrue(any(tekstas in str(m).lower() for m in ats.context['messages']))

class VienalaikiuMokejimuTestai(MokejimoDuomenys,TransactionTestCase):
    def setUp(self):
        if connection.vendor!='mysql' or not connection.features.has_select_for_update:
            self.skipTest('TA-40 reikia MySQL su eilučių užrakinimu')
        self.paruosti_mokejima(pratesimas=True)

    def test_ta40_vienalaikis_pratesimo_patvirtinimo_dublis(self):
        iki=self.n.galioja_iki
        barrier=Barrier(2)
        def darbas():
            close_old_connections()
            try:
                barrier.wait(timeout=15)
                return self.rezultatas('tas-pats-op').pk
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            darbai=[pool.submit(darbas) for _ in range(2)]
            self.assertEqual([d.result(timeout=30) for d in darbai],[self.m.pk]*2)
        self.n.refresh_from_db(); self.m.refresh_from_db()
        self.assertEqual(self.n.galioja_iki,iki+timedelta(days=30))
        self.assertEqual(self.m.busena,Mokejimas.Busena.SEKMINGAS)
        self.assertEqual(self.n.mokejimai.count(),1)
