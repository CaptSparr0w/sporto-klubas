"""ISPK reikalavimais grindžiami testai. TA numeriai iš bendro Word plano.
Faktinė būsena nustatoma tik paleidus testus projekto testavimo aplinkoje.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from django.core import mail
from django.db import IntegrityError, close_old_connections, connection, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from bendra.models import VeiksmuZurnalas
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija
from tvarkarastis.models import Treniruote

from .pagalbiniai import Duomenys


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class RezervacijuTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()
        self.prisijungti(self.a)

    def test_ta43_atsisakymas_ir_sekminga_rezervacija(self):
        ats = self.client.get(self.rezervavimo_url())
        self.assertEqual(ats.status_code, 200)
        self.assertFalse(Rezervacija.objects.exists())
        # Atsisakymas: išeinama iš patvirtinimo formos nepateikus POST.
        self.client.get(reverse('rezervacijos:index'))
        self.assertFalse(Rezervacija.objects.exists())
        self.client.post(self.rezervavimo_url())
        self.assertEqual(self.aktyvios().filter(klientas=self.a).count(), 1)
        ats = self.client.get(reverse('rezervacijos:index'))
        self.assertEqual(ats.context['treniruotes'][0].laisvos_vietos, 1)

    def test_ta43_rezervacijos_patvirtinimo_laiskas(self):
        # PF3 – tikrinamas reikalavimas, ne vien dabartinė realizacija.
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.rezervavimo_url())
        self.assertEqual(self.aktyvios().count(), 1)
        self.assertTrue(any(self.a.el_pastas in m.to and self.t.pavadinimas in m.body
                            for m in getattr(mail, 'outbox', [])), 'PF3: klientui neišsiųstas patvirtinimas')

    def test_ta44_netinkamos_treniruotes(self):
        variantai = [self.treniruote('Juodraštis', busena=Treniruote.Busena.JUODRASTIS),
                    self.treniruote('Atšaukta', busena=Treniruote.Busena.ATSAUKTA),
                    self.treniruote('Praeitis', dienos=-1), self.treniruote('Pilna', limitas=1)]
        Rezervacija.objects.create(klientas=self.b, treniruote=variantai[-1])
        for t in variantai:
            with self.subTest(treniruote=t.pavadinimas):
                ats = self.client.post(self.rezervavimo_url(t), follow=True)
                self.assertFalse(Rezervacija.objects.filter(klientas=self.a, treniruote=t).exists())
                self.assertTrue(list(ats.context['messages']) if ats.context else False,
                                'Turi būti pateikta atmetimo priežastis')

    def test_ta44_galutine_patikra_vieta_uzimta(self):
        self.t.vietu_limitas = 1
        self.t.save(update_fields=['vietu_limitas'])
        self.assertEqual(self.client.get(self.rezervavimo_url()).status_code, 200)
        Rezervacija.objects.create(klientas=self.b, treniruote=self.t)
        self.client.post(self.rezervavimo_url())
        self.assertEqual(self.aktyvios().count(), 1)
        self.assertFalse(self.aktyvios().filter(klientas=self.a).exists())

    def test_ta44_galutine_patikra_pakeista_busena(self):
        self.assertEqual(self.client.get(self.rezervavimo_url()).status_code, 200)
        self.t.busena = Treniruote.Busena.ATSAUKTA
        self.t.save(update_fields=['busena'])
        self.client.post(self.rezervavimo_url())
        self.assertFalse(self.aktyvios().exists())

    def test_ta44_nepatvirtinta_ar_deaktyvuota_paskyra(self):
        for busena in [Naudotojas.Busena.NEPATVIRTINTA, Naudotojas.Busena.DEAKTYVUOTA]:
            with self.subTest(busena=busena):
                self.a.paskyros_busena = Naudotojas.Busena.PATVIRTINTA
                self.a.save(update_fields=['paskyros_busena'])
                self.prisijungti(self.a)
                self.assertEqual(self.client.get(self.rezervavimo_url()).status_code, 200)
                self.a.paskyros_busena = busena
                self.a.save(update_fields=['paskyros_busena'])
                self.client.post(self.rezervavimo_url())
                self.assertFalse(self.aktyvios().exists())

    def test_ta47_nuoseklus_dvigubas_rezervavimas(self):
        self.client.post(self.rezervavimo_url())
        self.client.post(self.rezervavimo_url())
        self.assertEqual(self.aktyvios().count(), 1)

    def test_ta48_istorija_ir_atsaukimo_ribos(self):
        sena = self.treniruote('Praeities', dienos=-1)
        istorija = Rezervacija.objects.create(klientas=self.a, treniruote=sena)
        sava = Rezervacija.objects.create(klientas=self.a, treniruote=self.t)
        svetima = Rezervacija.objects.create(klientas=self.b, treniruote=self.t)
        atsaukta = Rezervacija.objects.create(klientas=self.a, treniruote=self.t,
                                              busena=Rezervacija.Busena.ATSAUKTA)
        ats = self.client.get(reverse('rezervacijos:mano_rezervacijos'))
        self.assertCountEqual([r.pk for r in ats.context['rezervacijos']], [istorija.pk, sava.pk, atsaukta.pk])
        self.assertEqual(self.client.post(self.atsaukimo_url(svetima)).status_code, 404)
        self.client.post(self.atsaukimo_url(istorija))
        istorija.refresh_from_db()
        self.assertEqual(istorija.busena, Rezervacija.Busena.AKTYVI)
        self.client.post(self.atsaukimo_url(sava))
        sava.refresh_from_db()
        self.assertEqual(sava.busena, Rezervacija.Busena.ATSAUKTA)
        self.assertIsNotNone(sava.atsaukta_at)
        laikas = sava.atsaukta_at
        self.client.post(self.atsaukimo_url(sava))
        sava.refresh_from_db()
        self.assertEqual(sava.atsaukta_at, laikas)
        self.assertEqual(self.aktyvios().count(), 1)

    def test_ta48_atsaukimo_laiskas(self):
        sava = Rezervacija.objects.create(klientas=self.a, treniruote=self.t)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.atsaukimo_url(sava))
        sava.refresh_from_db()
        self.assertEqual(sava.busena, Rezervacija.Busena.ATSAUKTA)
        self.assertTrue(any(self.a.el_pastas in m.to and self.t.pavadinimas in m.body
                            for m in getattr(mail, 'outbox', [])), 'PF3: nėra atšaukimo laiško')

    def test_ta49_admin_rezervavimas_ir_atmetimas(self):
        self.prisijungti(self.admin)
        url = reverse('rezervacijos:admin_sukurti')
        self.client.post(url, {'klientas': self.a.pk, 'treniruote': self.t.pk})
        self.assertEqual(self.aktyvios().filter(klientas=self.a).count(), 1)
        be_narystes = self.naudotojas('be_narystes')
        self.client.post(url, {'klientas': be_narystes.pk, 'treniruote': self.t.pk})
        self.assertFalse(self.aktyvios().filter(klientas=be_narystes).exists())
        Rezervacija.objects.create(klientas=self.b, treniruote=self.t)
        trecias = self.naudotojas('trecias')
        self.naryste(trecias)
        self.client.post(url, {'klientas': trecias.pk, 'treniruote': self.t.pk})
        self.assertEqual(self.aktyvios().count(), 2)
        ats = self.client.get(reverse('rezervacijos:index'))
        self.assertEqual(len(ats.context['rezervacijos']), 2)
        r = self.aktyvios().get(klientas=self.a)
        self.client.post(self.atsaukimo_url(r))
        r.refresh_from_db()
        self.assertEqual(r.busena, Rezervacija.Busena.ATSAUKTA)

    def test_ta49_admin_veiksmu_auditas_ir_laiskas(self):
        self.prisijungti(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('rezervacijos:admin_sukurti'),
                             {'klientas': self.a.pk, 'treniruote': self.t.pk})
        r = self.aktyvios().get(klientas=self.a)
        with self.subTest(tikrinimas='PF6'):
            self.assertTrue(VeiksmuZurnalas.objects.filter(vykdytojas=self.admin,
                objekto_id=r.pk, veiksmas=VeiksmuZurnalas.Veiksmas.SUKURTA,
                objekto_tipas__iexact=Rezervacija._meta.model_name,
                veiksmo_laikas__gte=self.dabar).exists(), 'PF6: nėra rezervacijos sukūrimo audito įrašo')
        with self.subTest(tikrinimas='PF3'):
            self.assertTrue(any(self.a.el_pastas in m.to for m in getattr(mail, 'outbox', [])))

    def test_ta50_perkelimas_ir_pilnos_treniruotes_atmetimas(self):
        self.prisijungti(self.admin)
        r = Rezervacija.objects.create(klientas=self.a, treniruote=self.t)
        pilna = self.treniruote('Pilna', limitas=1)
        Rezervacija.objects.create(klientas=self.b, treniruote=pilna)
        nauja = self.treniruote('Nauja', dienos=5)
        url = reverse('rezervacijos:admin_perkelti', args=[r.pk])
        self.client.post(url, {'treniruote': pilna.pk})
        r.refresh_from_db()
        self.assertEqual(r.busena, Rezervacija.Busena.AKTYVI)
        self.assertFalse(self.aktyvios(pilna).filter(klientas=self.a).exists())
        self.client.post(url, {'treniruote': nauja.pk})
        r.refresh_from_db()
        self.assertEqual(r.busena, Rezervacija.Busena.ATSAUKTA)
        self.assertEqual(self.aktyvios(nauja).filter(klientas=self.a).count(), 1)

    def test_ta50_perkelimo_transakcijos_atkurimas(self):
        self.prisijungti(self.admin)
        r = Rezervacija.objects.create(klientas=self.a, treniruote=self.t)
        nauja = self.treniruote('Nauja', dienos=5)
        self.client.raise_request_exception = False
        with patch('rezervacijos.views.Rezervacija.objects.create', side_effect=IntegrityError('testinė klaida')) as klaida:
            ats = self.client.post(reverse('rezervacijos:admin_perkelti', args=[r.pk]), {'treniruote': nauja.pk})
        klaida.assert_called_once()
        r.refresh_from_db()
        self.assertEqual(r.busena, Rezervacija.Busena.AKTYVI)
        self.assertFalse(self.aktyvios(nauja).exists())
        self.assertIsNone(ats.exc_info, f'NR08–NR10: neapdorota DB išimtis (HTTP {ats.status_code})')
        self.assertLess(ats.status_code, 500, 'NR: klaida turi būti apdorojama, ne HTTP 500')


class VienalaikiuRezervacijuTestai(Duomenys, TransactionTestCase):
    def setUp(self):
        self.paruosti()
        if connection.vendor != 'mysql' or not connection.features.has_select_for_update:
            self.skipTest('TA-46/47 būtina MySQL su eilučių užrakinimu; SQLite netinka.')

    def vienu_metu(self, pirmas, antras, treniruote):
        barjeras = Barrier(2)
        url = self.rezervavimo_url(treniruote)
        def uzklausa(pk):
            close_old_connections()
            try:
                c = Client()
                c.force_login(Naudotojas.objects.get(pk=pk))
                barjeras.wait(timeout=15)
                ats = c.post(url)
                return ats.status_code
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as vykdytojas:
            darbai = [vykdytojas.submit(uzklausa, pk) for pk in [pirmas.pk, antras.pk]]
            return [d.result(timeout=30) for d in darbai]

    def test_ta46_paskutine_vieta(self):
        for i in range(3):
            with self.subTest(bandymas=i+1):
                t = self.treniruote(f'Paskutinė vieta {i}', limitas=1)
                ats = self.vienu_metu(self.a, self.b, t)
                self.assertTrue(all(kodas < 500 for kodas in ats))
                self.assertEqual(self.aktyvios(t).count(), 1)

    def test_ta47_vieno_kliento_dvi_uzklausos(self):
        for i in range(3):
            with self.subTest(bandymas=i+1):
                t = self.treniruote(f'Dublis {i}', limitas=2)
                ats = self.vienu_metu(self.a, self.a, t)
                self.assertTrue(all(kodas < 500 for kodas in ats))
                self.assertEqual(self.aktyvios(t).filter(klientas=self.a).count(), 1)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PapildomiRezervacijuTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()
        self.prisijungti(self.a)

    def test_ta60_patvirtinimas_ir_atmetimo_pranesimas(self):
        ats=self.client.post(self.rezervavimo_url(),follow=True)
        from django.contrib.messages import SUCCESS, ERROR
        self.assertTrue(any(m.level==SUCCESS for m in ats.context['messages']))
        self.assertEqual(self.aktyvios().count(),1)
        ats=self.client.post(self.rezervavimo_url(),follow=True)
        self.assertTrue(any(m.level==ERROR for m in ats.context['messages']))
        self.assertEqual(self.aktyvios().count(),1)

    def test_ta50_perkelimas_i_praeiti_ar_po_narystes_pabaigos(self):
        self.prisijungti(self.admin)
        r=Rezervacija.objects.create(klientas=self.a,treniruote=self.t)
        for t in (self.treniruote('Praeitis',dienos=-1),self.treniruote('Po narystės',dienos=45)):
            with self.subTest(t=t.pavadinimas):
                ats=self.client.post(reverse('rezervacijos:admin_perkelti',args=[r.pk]),{'treniruote':t.pk})
                self.assertLess(ats.status_code,500)
                r.refresh_from_db(); self.assertEqual(r.busena,Rezervacija.Busena.AKTYVI)
                self.assertFalse(self.aktyvios(t).exists())

    def test_ta61_pasto_sutrikimas_neatsaukia_rezervacijos(self):
        from django.core.mail.backends.locmem import EmailBackend
        # Pirmiausia patikrinama būtina prielaida: įprastas PF3 laiškas.
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.rezervavimo_url())
        self.assertEqual(self.aktyvios().filter(klientas=self.a).count(), 1)
        if not any(self.a.el_pastas in m.to for m in getattr(mail, 'outbox', [])):
            self.skipTest('BLOCKED TA-61: PF3 rezervacijos laiškas nesiunčiamas; atskirai tikrinama TA-43')
        kita = self.treniruote('Pašto sutrikimo treniruotė', dienos=5)
        self.client.raise_request_exception = False
        # NR10: tikrinamas ir klaidos registravimas, ir operacijos išlikimas.
        with self.assertLogs(level='WARNING') as zurnalas:
            with patch.object(EmailBackend, 'send_messages', side_effect=OSError('Imituotas pašto sutrikimas')) as siuntimas:
                with self.captureOnCommitCallbacks(execute=True):
                    ats = self.client.post(self.rezervavimo_url(kita))
            self.assertTrue(siuntimas.called, 'TA-61: pašto sutrikimas nebuvo imituotas')
            self.assertEqual(self.aktyvios(kita).filter(klientas=self.a).count(), 1)
            self.assertIsNone(ats.exc_info, 'NR10: neapdorota pašto siuntimo išimtis')
            self.assertLess(ats.status_code, 500)
        self.assertTrue(any(
            (r.exc_info and isinstance(r.exc_info[1], OSError))
            or any(z in r.getMessage().lower() for z in ('pašto', 'laišk', 'email', 'mail', 'pašt'))
            for r in zurnalas.records), 'NR10: nerasta pašto klaidos žurnale')
