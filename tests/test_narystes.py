"""ISPK reikalavimais grindžiami testai. TA numeriai iš bendro Word plano.
Faktinė būsena nustatoma tik paleidus testus projekto testavimo aplinkoje.
"""
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from narystes.models import Naryste

from .pagalbiniai import Duomenys


class NarystesGaliojimoTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()
        self.prisijungti(self.a)

    def test_ta45_narystes_galiojimo_variantai(self):
        Naryste.objects.filter(klientas=self.a).delete()
        self.client.post(self.rezervavimo_url())
        self.assertFalse(self.aktyvios().exists())
        n = self.naryste(self.a)
        data = timezone.localdate(self.t.pradzia)
        for busena, iki in [(Naryste.Busena.PASIBAIGUSI, self.siandien - timedelta(days=1)),
                           (Naryste.Busena.AKTYVI, data - timedelta(days=1)),
                           (Naryste.Busena.LAUKIAMA_MOKEJIMO, data)]:
            with self.subTest(busena=busena, iki=iki):
                n.busena, n.galioja_nuo, n.galioja_iki = busena, self.siandien-timedelta(days=10), iki
                n.save()
                self.client.post(self.rezervavimo_url())
                self.assertFalse(self.aktyvios().exists())
        n.busena, n.galioja_iki = Naryste.Busena.AKTYVI, data
        n.save()
        self.client.post(self.rezervavimo_url())
        self.assertEqual(self.aktyvios().count(), 1)


class NarystesPapildomiTestai(Duomenys, TestCase):
    def setUp(self):
        from narystes.models import NarystesPlanas
        self.paruosti()
        self.c = self.naudotojas('be_narystes')
        self.planas2 = NarystesPlanas.objects.create(pavadinimas='Savaitinė', trukme_dienomis=7,kaina=12)

    def test_ta36_perziura_be_patvirtinimo_nesukuria_uzsakymo(self):
        from django.urls import reverse
        from narystes.models import Mokejimas
        self.prisijungti(self.c)
        ats = self.client.get(reverse('narystes:plano_isigijimas', args=[self.planas.pk]))
        self.assertContains(ats, self.planas.pavadinimas)
        self.assertFalse(Naryste.objects.filter(klientas=self.c).exists())
        self.assertFalse(Mokejimas.objects.filter(naryste__klientas=self.c).exists())

    def test_ta36_deaktyvuotas_planas_nepratesiamas(self):
        from django.urls import reverse
        from narystes.models import NarystesPlanas
        n = Naryste.objects.get(klientas=self.a)
        self.planas.busena = NarystesPlanas.Busena.NEAKTYVUS
        self.planas.save(update_fields=['busena'])
        self.prisijungti(self.a)
        ats = self.client.post(reverse('narystes:pratesimo_patvirtinimas', args=[n.pk,self.planas.pk]), {'kaina':'39.00','trukme_dienomis':'30'})
        self.assertLess(ats.status_code,500)
        self.assertFalse(n.mokejimai.exists())
        n.refresh_from_db()
        self.assertEqual(n.busena, Naryste.Busena.AKTYVI)
        self.assertEqual(n.galioja_iki,self.siandien+timedelta(days=30))

    def test_ta36_uzsakymo_kaina_ir_trukme_islieka_pakeitus_plana(self):
        from django.urls import reverse
        from narystes.models import Mokejimas
        self.prisijungti(self.c)
        self.client.post(reverse('narystes:plano_isigijimas',args=[self.planas.pk]), {'kaina':'39.00','trukme_dienomis':'30'})
        m = Mokejimas.objects.get(naryste__klientas=self.c)
        self.prisijungti(self.admin)
        self.client.post(reverse('narystes:plano_redagavimas',args=[self.planas.pk]), {'pavadinimas':self.planas.pavadinimas,'kaina':'55.00','trukme_dienomis':'60'})
        self.planas.refresh_from_db(); m.refresh_from_db()
        self.assertEqual(self.planas.kaina,55)
        self.assertEqual(self.planas.trukme_dienomis,60)
        self.assertEqual(m.suma,39)
        self.assertEqual(m.trukme_dienomis_pirkimo_metu,30)

    def test_ta37_istorija_atskirta_ir_galiojimo_ribos(self):
        from django.urls import reverse
        from narystes.galiojimas import galiojancios_narystes
        n = Naryste.objects.get(klientas=self.a)
        self.prisijungti(self.a)
        for dienos in (0,7):
            with self.subTest(dienos=dienos):
                n.galioja_iki=self.siandien+timedelta(days=dienos); n.save(update_fields=['galioja_iki'])
                ats=self.client.get(reverse('narystes:mano_naryste'))
                self.assertEqual(ats.status_code,200)
                self.assertEqual([x.pk for x in ats.context['narystes']],[n.pk])
                self.assertTrue(galiojancios_narystes(self.a,n.galioja_iki).filter(pk=n.pk).exists())
                self.assertFalse(galiojancios_narystes(self.a,n.galioja_iki+timedelta(days=1)).filter(pk=n.pk).exists())

    def test_ta45_pirkimo_nesekme_ir_sekme_pries_rezervavima(self):
        from django.urls import reverse
        from narystes.models import Mokejimas
        self.prisijungti(self.c)
        self.client.post(self.rezervavimo_url())
        self.assertFalse(self.aktyvios().exists())
        self.client.post(reverse('narystes:plano_isigijimas',args=[self.planas.pk]), {'kaina':'39.00','trukme_dienomis':'30'})
        n=Naryste.objects.get(klientas=self.c)
        m=n.mokejimai.get()
        self.client.post(reverse('narystes:mokejimo_imitacija',args=[m.pk]),{'busena':Mokejimas.Busena.NESEKMINGAS})
        self.client.post(self.rezervavimo_url())
        self.assertFalse(self.aktyvios().exists())
        self.client.post(reverse('narystes:pakartoti_mokejima',args=[n.pk]))
        m=n.mokejimai.get(busena=Mokejimas.Busena.INICIJUOTAS)
        self.client.post(reverse('narystes:mokejimo_imitacija',args=[m.pk]),{'busena':Mokejimas.Busena.SEKMINGAS})
        self.client.post(self.rezervavimo_url())
        self.assertEqual(self.aktyvios().filter(klientas=self.c).count(),1)
