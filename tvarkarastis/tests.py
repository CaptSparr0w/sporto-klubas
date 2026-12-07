"""DR13–DR15, DR23–DR30, PF1/PF4/PF6: elgsena ir teisių ribos."""
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from bendra.models import VeiksmuZurnalas
from narystes.models import Naryste, NarystesPlanas
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija, RezervacijosPranesimas
from . import services
from .models import LaikoPasiulymas, TrenerioGalimasLaikas, Treniruote


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class TvarkarascioTestai(TestCase):
    @classmethod
    def setUpTestData(cls):
        def user(name, role):
            return Naudotojas.objects.create_user(name + '@example.test', vardas=name, pavarde='Testas',
                role=role, paskyros_busena=Naudotojas.Busena.PATVIRTINTA)
        cls.admin = user('Admin', Naudotojas.Role.ADMINISTRATORIUS)
        cls.treneris = user('Jonas', Naudotojas.Role.TRENERIS)
        cls.kitas = user('Egle', Naudotojas.Role.TRENERIS)
        cls.klientas = user('Ona', Naudotojas.Role.KLIENTAS)
        cls.pradzia = (timezone.now() + timedelta(days=10)).replace(hour=10, minute=0, second=0, microsecond=0)
        cls.laikas = TrenerioGalimasLaikas.objects.create(treneris=cls.treneris, pradzia=cls.pradzia-timedelta(hours=2), pabaiga=cls.pradzia+timedelta(days=2))
        TrenerioGalimasLaikas.objects.create(treneris=cls.kitas, pradzia=cls.laikas.pradzia, pabaiga=cls.laikas.pabaiga)
        cls.planas = NarystesPlanas.objects.create(pavadinimas='Testinis', trukme_dienomis=30, kaina=20)
        cls.naryste = Naryste.objects.create(klientas=cls.klientas, planas=cls.planas, busena=Naryste.Busena.AKTYVI,
            galioja_nuo=timezone.localdate(), galioja_iki=timezone.localdate(cls.pradzia))

    def duomenys(self, **kw):
        d = dict(pavadinimas='Joga', treneris=self.treneris, sale=Treniruote.Sale.JOGOS,
                 pradzia=self.pradzia, trukme_min=60, vietu_limitas=10, versija=0)
        d.update(kw)
        return d

    def kurti(self, **kw):
        return services.saugoti_pasiulyma(self.admin, self.duomenys(**kw))

    def patvirtinti(self, t):
        p = LaikoPasiulymas.objects.get(treniruote=t)
        services.atsakyti(p.treneris, p.pk, dict(versija=p.versija, sprendimas='patvirtinti', atsakymas='Tinka'))
        return p

    def skelbti(self, **kw):
        t = self.kurti(**kw)
        self.patvirtinti(t)
        services.paskelbti(self.admin, t.pk, 1)
        t.refresh_from_db()
        return t

    def rezervuoti(self, t):
        return Rezervacija.objects.create(treniruote=t, klientas=self.klientas)

    def post_data(self, **kw):
        d = self.duomenys(**kw)
        d['treneris'] = d['treneris'].pk
        d.update(self.laiko_duomenys(pradzia=d.pop('pradzia')))
        return d

    @staticmethod
    def laiko_duomenys(**laikai):
        d = {}
        for name, value in laikai.items():
            vietinis = timezone.localtime(value)
            d[name + '_0'] = vietinis.strftime('%Y-%m-%d')
            d[name + '_1'] = vietinis.strftime('%H:%M')
        return d

    def test_suderinimas_paskelbimas_laiskai_ir_zurnalas(self):
        with self.captureOnCommitCallbacks(execute=True):
            t = self.kurti()
            self.assertEqual(t.busena, Treniruote.Busena.JUODRASTIS)
            with self.assertRaisesMessage(ValidationError, 'patvirtintą'):
                services.paskelbti(self.admin, t.pk, 1)
            self.patvirtinti(t)
            services.paskelbti(self.admin, t.pk, 1)
        t.refresh_from_db()
        self.assertEqual(t.busena, Treniruote.Busena.PASKELBTA)
        self.assertIsNotNone(t.paskelbta_at)
        self.assertTrue(any(self.treneris.el_pastas in m.to for m in mail.outbox))
        self.assertTrue(any(self.admin.el_pastas in m.to for m in mail.outbox))
        self.assertTrue(VeiksmuZurnalas.objects.filter(objekto_tipas='treniruote', objekto_id=t.pk, veiksmas='sukurta').exists())

    def test_pakeitimas_laukia_ir_anuliuoja_patvirtinima(self):
        t = self.skelbti()
        self.rezervuoti(t)
        services.saugoti_pasiulyma(self.admin, self.duomenys(pradzia=t.pradzia+timedelta(hours=1), versija=1), t.pk)
        t.refresh_from_db()
        self.assertEqual(t.pradzia, self.pradzia)
        self.assertEqual(t.busena, Treniruote.Busena.PASKELBTA)
        p = t.pasiulymas
        self.assertEqual((p.versija, p.busena, p.atsakyta_at), (2, 'laukia', None))
        self.assertEqual(p.atsakymas, '')
        with self.assertRaises(ValidationError):
            services.paskelbti(self.admin, t.pk, 2)
        self.patvirtinti(t)
        with self.captureOnCommitCallbacks(execute=True):
            services.paskelbti(self.admin, t.pk, 2)
        t.refresh_from_db()
        self.assertEqual(t.pradzia, self.pradzia+timedelta(hours=1))
        self.assertTrue(RezervacijosPranesimas.objects.filter(klientas=self.klientas).exists())
        self.assertTrue(any(self.klientas.el_pastas in m.to for m in mail.outbox))

    def test_atmetimas_ir_naujas_pasiulymas(self):
        t = self.kurti()
        p = t.pasiulymas
        services.atsakyti(self.treneris, p.pk, dict(versija=1, sprendimas='atmesti', atsakymas='Netinka'))
        with self.assertRaises(ValidationError):
            services.paskelbti(self.admin, t.pk, 1)
        services.saugoti_pasiulyma(self.admin, self.duomenys(versija=1), t.pk)
        self.patvirtinti(t)
        services.paskelbti(self.admin, t.pk, 2)
        t.refresh_from_db()
        self.assertEqual(t.busena, 'paskelbta')

    def test_senas_atsakymas_ir_senas_admin_langas_atmetami(self):
        t = self.kurti()
        services.saugoti_pasiulyma(self.admin, self.duomenys(versija=1), t.pk)
        with self.assertRaisesMessage(ValidationError, 'pasikeitė'):
            services.atsakyti(self.treneris, t.pasiulymas.pk, dict(versija=1, sprendimas='patvirtinti', atsakymas=''))
        with self.assertRaisesMessage(ValidationError, 'pasikeitė'):
            services.saugoti_pasiulyma(self.admin, self.duomenys(versija=1), t.pk)

    def test_trenerio_konfliktas_kitoje_saleje(self):
        self.skelbti()
        with self.assertRaisesMessage(ValidationError, 'Treneris'):
            self.kurti(sale=Treniruote.Sale.MAZOJI, pradzia=self.pradzia+timedelta(minutes=30))

    def test_sales_konfliktas_su_kitu_treneriu(self):
        self.skelbti()
        with self.assertRaisesMessage(ValidationError, 'Salė'):
            self.kurti(treneris=self.kitas, pradzia=self.pradzia-timedelta(minutes=30))

    def test_gretimos_treniruotes_leidziamos(self):
        self.skelbti()
        t = self.skelbti(pradzia=self.pradzia+timedelta(hours=1))
        self.assertEqual(t.busena, 'paskelbta')

    def test_paskelbimas_pakartoja_konfliktu_patikra(self):
        t = self.kurti()
        self.patvirtinti(t)
        self.skelbti(treneris=self.kitas)
        with self.assertRaisesMessage(ValidationError, 'Salė'):
            services.paskelbti(self.admin, t.pk, 1)
        t.refresh_from_db()
        self.assertEqual(t.busena, 'juodrastis')

    def test_galimas_laikas_turi_apimti_visa_treniruote(self):
        with self.assertRaisesMessage(ValidationError, 'netelpa'):
            self.kurti(pradzia=self.laikas.pabaiga-timedelta(minutes=30))
        with self.assertRaisesMessage(ValidationError, 'netelpa'):
            self.kurti(pradzia=self.laikas.pradzia-timedelta(minutes=30))

    def test_neteisingos_datos_trukme_limitas(self):
        for kw in [dict(pradzia=timezone.now()-timedelta(days=1)), dict(trukme_min=0), dict(vietu_limitas=0)]:
            with self.subTest(kw=kw), self.assertRaises(ValidationError):
                self.kurti(**kw)
        self.assertFalse(Treniruote.objects.exists())

    def test_neaktyvus_treneris_neleidziamas(self):
        self.treneris.paskyros_busena = Naudotojas.Busena.DEAKTYVUOTA
        self.treneris.save()
        with self.assertRaisesMessage(ValidationError, 'aktyvų'):
            self.kurti()

    def test_vietu_limitas_nezemiau_aktyviu_rezervaciju(self):
        t = self.skelbti()
        self.rezervuoti(t)
        kitas = Naudotojas.objects.create_user('kitas@example.test', vardas='Kitas', pavarde='Testas')
        Rezervacija.objects.create(klientas=kitas, treniruote=t)
        with self.assertRaisesMessage(ValidationError, 'aktyvių rezervacijų'):
            services.saugoti_pasiulyma(self.admin, self.duomenys(versija=1, vietu_limitas=1), t.pk)

    def test_naryste_nauju_laiku_ir_pabaigos_diena(self):
        t = self.skelbti()
        self.rezervuoti(t)
        services.saugoti_pasiulyma(self.admin, self.duomenys(versija=1, pradzia=self.pradzia+timedelta(hours=1)), t.pk)
        with self.assertRaisesMessage(ValidationError, 'narystė'):
            services.saugoti_pasiulyma(self.admin, self.duomenys(versija=2, pradzia=self.pradzia+timedelta(days=1)), t.pk)
        t.refresh_from_db()
        self.assertEqual(t.pradzia, self.pradzia)

    def test_narystes_ir_limito_patikra_paskelbimo_metu(self):
        t = self.skelbti()
        services.saugoti_pasiulyma(self.admin, self.duomenys(versija=1, pradzia=self.pradzia+timedelta(days=1)), t.pk)
        self.patvirtinti(t)
        self.rezervuoti(t)
        with self.assertRaisesMessage(ValidationError, 'narystė'):
            services.paskelbti(self.admin, t.pk, 2)
        t.refresh_from_db()
        self.assertEqual(t.pradzia, self.pradzia)
        Naryste.objects.filter(pk=self.naryste.pk).update(galioja_iki=timezone.localdate(self.pradzia)+timedelta(days=1))
        services.paskelbti(self.admin, t.pk, 2)

    def test_limito_patikra_paskelbimo_metu(self):
        t = self.skelbti()
        services.saugoti_pasiulyma(self.admin, self.duomenys(versija=1, vietu_limitas=1), t.pk)
        self.patvirtinti(t)
        self.rezervuoti(t)
        Rezervacija.objects.create(klientas=self.kitas, treniruote=t)
        with self.assertRaisesMessage(ValidationError, 'aktyvių rezervacijų'):
            services.paskelbti(self.admin, t.pk, 2)

    def test_atsaukimas_issaugo_istorija_ir_informuoja(self):
        t = self.skelbti()
        r = self.rezervuoti(t)
        with self.captureOnCommitCallbacks(execute=True):
            services.nutraukti(self.admin, t.pk, 1)
        t.refresh_from_db(); r.refresh_from_db()
        self.assertEqual((t.busena, r.busena), ('atsaukta', 'atsaukta'))
        self.assertIsNotNone(r.atsaukta_at)
        self.assertTrue(VeiksmuZurnalas.objects.filter(objekto_tipas='rezervacija', objekto_id=r.pk, veiksmas='atsaukta').exists())
        self.assertTrue(RezervacijosPranesimas.objects.filter(klientas=self.klientas, tekstas__contains='atšaukta').exists())
        self.assertEqual(len(mail.outbox), 2)
        with self.assertRaisesMessage(ValidationError, 'istoriją'):
            services.nutraukti(self.admin, t.pk, 1, salinti=True)

    def test_salinimas_be_istorijos_islaiko_audita(self):
        t = self.kurti()
        pk = t.pk
        services.nutraukti(self.admin, pk, 1, salinti=True)
        self.assertFalse(Treniruote.objects.filter(pk=pk).exists())
        self.assertTrue(VeiksmuZurnalas.objects.filter(objekto_tipas='treniruote', objekto_id=pk, veiksmas='pasalinta').exists())

    def test_atsaukta_treniruote_nebeuzimta_ir_neberedaguojama(self):
        t = self.skelbti()
        services.nutraukti(self.admin, t.pk, 1)
        self.skelbti()
        with self.assertRaisesMessage(ValidationError, 'Atšauktos'):
            services.saugoti_pasiulyma(self.admin, self.duomenys(versija=1), t.pk)

    def test_laiko_salinimas_ir_keitimas_saugo_paskelbta_tvarkarasti(self):
        self.skelbti()
        self.client.force_login(self.treneris)
        url = reverse('tvarkarastis:laiko_salinimas', args=[self.laikas.pk])
        r = self.client.post(url, {'versija':0, 'patvirtinu':'on'})
        self.assertContains(r, 'liktų už galimo darbo laiko')
        self.assertTrue(TrenerioGalimasLaikas.objects.filter(pk=self.laikas.pk).exists())
        r = self.client.post(reverse('tvarkarastis:laiko_redagavimas', args=[self.laikas.pk]),
            self.laiko_duomenys(pradzia=self.laikas.pradzia, pabaiga=self.pradzia))
        self.assertContains(r, 'liktų už galimo darbo laiko')

    def test_laiko_crud_ir_neteisingas_intervalas(self):
        self.client.force_login(self.treneris)
        r = self.client.post(reverse('tvarkarastis:laiko_kurimas'),
            self.laiko_duomenys(pradzia=self.pradzia, pabaiga=self.pradzia-timedelta(hours=1)))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['forma'].errors)
        data = self.laiko_duomenys(pradzia=self.pradzia, pabaiga=self.pradzia+timedelta(hours=1))
        r = self.client.post(reverse('tvarkarastis:laiko_kurimas'), data)
        self.assertEqual(r.status_code, 302)
        l = TrenerioGalimasLaikas.objects.filter(treneris=self.treneris).latest('pk')
        self.assertEqual(self.client.post(reverse('tvarkarastis:laiko_redagavimas', args=[l.pk]), data).status_code, 302)
        self.assertEqual(self.client.post(reverse('tvarkarastis:laiko_salinimas', args=[l.pk]), {'versija':0,'patvirtinu':'on'}).status_code, 302)
        self.assertFalse(TrenerioGalimasLaikas.objects.filter(pk=l.pk).exists())

    def test_gretimi_intervalai_padengia_laika(self):
        TrenerioGalimasLaikas.objects.filter(treneris=self.treneris).delete()
        for a,b in [(-1, .5),(.5,2)]:
            TrenerioGalimasLaikas.objects.create(treneris=self.treneris, pradzia=self.pradzia+timedelta(hours=a), pabaiga=self.pradzia+timedelta(hours=b))
        self.skelbti()

    def test_treneris_mato_tik_savo_paskelbtas_ir_aktyvius_dalyvius(self):
        t = self.skelbti()
        self.rezervuoti(t)
        Rezervacija.objects.create(klientas=self.kitas, treniruote=t, busena='atsaukta')
        self.kurti(treneris=self.kitas, sale='mazoji', pavadinimas='Svetima')
        self.kurti(pradzia=self.pradzia+timedelta(hours=2), pavadinimas='Juodrastis')
        self.client.force_login(self.treneris)
        r = self.client.get(reverse('tvarkarastis:index'))
        self.assertContains(r, 'Joga')
        self.assertNotContains(r, 'Svetima')
        self.assertNotContains(r, 'Juodrastis')
        r = self.client.get(reverse('tvarkarastis:dalyviai', args=[t.pk]))
        self.assertContains(r, self.klientas.vardas)
        self.assertNotContains(r, '<td>Egle</td>', html=True)
        self.client.force_login(self.kitas)
        self.assertEqual(self.client.get(reverse('tvarkarastis:dalyviai', args=[t.pk])).status_code,404)

    def test_filtravimas_pagal_vietine_data(self):
        self.skelbti()
        self.client.force_login(self.treneris)
        data = timezone.localdate(self.pradzia).isoformat()
        r = self.client.get(reverse('tvarkarastis:index'), {'nuo':data,'iki':data,'pavadinimas':'Joga'})
        self.assertEqual(len(r.context['treniruotes']),1)
        r = self.client.get(reverse('tvarkarastis:index'), {'nuo':data,'iki':'2000-01-01'})
        self.assertTrue(r.context['forma'].errors)
        self.assertEqual(len(r.context['treniruotes']),0)

    def test_teises_visuose_languose_ir_svetimi_pasiulymai(self):
        t = self.kurti()
        self.client.force_login(self.kitas)
        for name,pk in [('atsakymas',t.pasiulymas.pk),('laiko_redagavimas',self.laikas.pk),('laiko_salinimas',self.laikas.pk)]:
            for method in (self.client.get,self.client.post):
                self.assertEqual(method(reverse('tvarkarastis:'+name,args=[pk])).status_code,404)
        self.client.force_login(self.treneris)
        for name in ['kurti','zurnalas']:
            self.assertEqual(self.client.get(reverse('tvarkarastis:'+name)).status_code,403)
        for name in ['redaguoti','paskelbti','atsaukti','pasalinti']:
            self.assertEqual(self.client.post(reverse('tvarkarastis:'+name,args=[t.pk]),{}).status_code,403)
        self.client.force_login(self.klientas)
        for name in ['index','laikai','pasiulymai','pranesimai','zurnalas','kurti','laiko_kurimas']:
            self.assertEqual(self.client.get(reverse('tvarkarastis:'+name)).status_code,403)

    def test_visi_staff_langai_renderinami_ir_get_nekeicia(self):
        t = self.kurti()
        for user in [self.admin,self.treneris]:
            self.client.force_login(user)
            for name in ['index','laikai','pasiulymai','pranesimai']:
                self.assertEqual(self.client.get(reverse('tvarkarastis:'+name)).status_code,200)
        self.client.force_login(self.admin)
        for name in ['kurti','zurnalas']:
            self.assertEqual(self.client.get(reverse('tvarkarastis:'+name)).status_code,200)
        for name in ['redaguoti','paskelbti','atsaukti','pasalinti']:
            self.assertEqual(self.client.get(reverse('tvarkarastis:'+name,args=[t.pk])).status_code,200)
        self.assertTrue(Treniruote.objects.filter(pk=t.pk,busena='juodrastis').exists())
        self.client.force_login(self.treneris)
        for name,pk in [('atsakymas',t.pasiulymas.pk),('laiko_redagavimas',self.laikas.pk),('laiko_salinimas',self.laikas.pk)]:
            self.assertEqual(self.client.get(reverse('tvarkarastis:'+name,args=[pk])).status_code,200)
        self.assertEqual(self.client.get(reverse('tvarkarastis:laiko_kurimas')).status_code,200)

    def test_admin_forma_ir_paskelbimo_patvirtinimas(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('tvarkarastis:kurti'), self.post_data())
        self.assertEqual(r.status_code,302)
        t = Treniruote.objects.get()
        r = self.client.post(reverse('tvarkarastis:redaguoti',args=[t.pk]), self.post_data(versija=1))
        self.assertEqual(r.status_code,302)
        self.patvirtinti(t)
        url = reverse('tvarkarastis:paskelbti',args=[t.pk])
        self.assertEqual(self.client.post(url,{'versija':2}).status_code,200)
        t.refresh_from_db()
        self.assertEqual(t.busena,'juodrastis')
        self.assertEqual(self.client.post(url,{'versija':2,'patvirtinu':'on'}).status_code,302)
        t.refresh_from_db()
        self.assertEqual(t.busena,'paskelbta')

    def test_formos_priima_ir_atvaizduoja_24_valandu_laika(self):
        from .forms import LaikoForma, TreniruotesForma
        data = self.post_data()
        data['pradzia_1'] = '18:30'
        treniruotes_forma = TreniruotesForma(data)
        self.assertTrue(treniruotes_forma.is_valid(), treniruotes_forma.errors)
        self.assertEqual(timezone.localtime(treniruotes_forma.cleaned_data['pradzia']).hour, 18)
        laiko_data = {k: v for k, v in data.items() if k.startswith('pradzia_')}
        laiko_data.update(pabaiga_0=data['pradzia_0'], pabaiga_1='23:59')
        laiko_forma = LaikoForma(laiko_data)
        self.assertTrue(laiko_forma.is_valid(), laiko_forma.errors)
        for forma in [treniruotes_forma, laiko_forma]:
            html = str(type(forma)(instance=forma.instance)['pradzia'])
            self.assertIn('value="18:30"', html)
            self.assertNotIn('datetime-local', html)
        for laikas in ['06:30 PM', '24:00', '18:60']:
            for forma_cls, duomenys in [(TreniruotesForma, data), (LaikoForma, laiko_data)]:
                with self.subTest(forma=forma_cls.__name__, laikas=laikas):
                    forma = forma_cls({**duomenys, 'pradzia_1': laikas})
                    self.assertFalse(forma.is_valid())
                    self.assertIn('pradzia', forma.errors)

    def test_csrf_ir_neprisijunges(self):
        self.assertEqual(self.client.get(reverse('tvarkarastis:index')).status_code,302)
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.admin)
        self.assertEqual(c.post(reverse('tvarkarastis:kurti'),self.post_data()).status_code,403)

    def test_pranesimai_skirti_tik_gavejui(self):
        RezervacijosPranesimas.objects.create(klientas=self.kitas, tekstas='Privati zinute')
        self.client.force_login(self.treneris)
        self.assertNotContains(self.client.get(reverse('tvarkarastis:pranesimai')),'Privati zinute')

    def test_pasto_klaida_neatsaukia_paskelbimo(self):
        t = self.kurti()
        self.patvirtinti(t)
        with patch('paskyros.laiskai.send_mail',side_effect=OSError('Testinis sutrikimas')):
            with self.assertLogs('paskyros.laiskai',level='ERROR'), self.captureOnCommitCallbacks(execute=True):
                services.paskelbti(self.admin,t.pk,1)
        t.refresh_from_db()
        self.assertEqual(t.busena,'paskelbta')
        self.assertTrue(RezervacijosPranesimas.objects.filter(klientas=self.treneris).exists())

    def test_trenerio_keitimas_informuoja_abu_trenerius_ir_klienta(self):
        t = self.skelbti()
        self.rezervuoti(t)
        services.saugoti_pasiulyma(self.admin,self.duomenys(versija=1,treneris=self.kitas,sale='mazoji'),t.pk)
        self.patvirtinti(t)
        with self.captureOnCommitCallbacks(execute=True):
            services.paskelbti(self.admin,t.pk,2)
        self.assertEqual({m.to[0] for m in mail.outbox},{self.treneris.el_pastas,self.kitas.el_pastas,self.klientas.el_pastas})
        self.client.force_login(self.treneris)
        self.assertEqual(self.client.get(reverse('tvarkarastis:dalyviai',args=[t.pk])).status_code,404)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class VienalaikioPaskelbimoTestai(TransactionTestCase):
    """Dvi nepriklausomos MySQL jungtys, skirtingi treneriai, ta pati salė."""
    def test_viena_sale_negali_buti_paskelbta_du_kartus(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import close_old_connections, connection
        from unittest import SkipTest
        from .models import TvarkarascioUzraktas
        if connection.vendor != 'mysql':
            raise SkipTest('Tikras eilučių užrakinimas tikrinamas MySQL.')
        TvarkarascioUzraktas.objects.get_or_create(pk=1)
        admin = Naudotojas.objects.create_user('a@parallel.test', role='administratorius', vardas='A', pavarde='A', paskyros_busena='patvirtinta')
        pradzia = timezone.now()+timedelta(days=20)
        treniruotes = []
        for i in range(2):
            treneris = Naudotojas.objects.create_user(f't{i}@parallel.test', role='treneris', vardas='T', pavarde=str(i), paskyros_busena='patvirtinta')
            TrenerioGalimasLaikas.objects.create(treneris=treneris, pradzia=pradzia-timedelta(hours=1), pabaiga=pradzia+timedelta(hours=2))
            t = services.saugoti_pasiulyma(admin, dict(pavadinimas=f'T{i}', treneris=treneris, sale='jogos', pradzia=pradzia, trukme_min=60, vietu_limitas=10, versija=0))
            services.atsakyti(treneris, t.pasiulymas.pk, dict(versija=1, sprendimas='patvirtinti', atsakymas=''))
            treniruotes.append(t.pk)
        barrier = Barrier(2)
        def publish(pk):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                services.paskelbti(admin, pk, 1)
                return 'paskelbta'
            except ValidationError:
                return 'konfliktas'
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            rezultatai = list(pool.map(publish, treniruotes))
        self.assertCountEqual(rezultatai, ['paskelbta','konfliktas'])
        self.assertEqual(Treniruote.objects.filter(busena='paskelbta').count(),1)
