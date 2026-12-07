"""TA-33, TA-51–56, TA-60/61: HTTP integraciniai testai pagal main 4061465.
Tikrinami rezultatai DB, formose ir pranešimuose, ne vien HTTP statusas.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.core import mail
from django.db import connection, connections, close_old_connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from bendra.models import VeiksmuZurnalas
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija
from tvarkarastis.models import (LaikoPasiulymas, TrenerioGalimasLaikas,
                                 Treniruote, TvarkarascioUzraktas)
from .pagalbiniai import Duomenys


class TvarkarascioDuomenys(Duomenys):
    def setup_schedule(self):
        self.paruosti()
        # TransactionTestCase išvalo ir duomenų migracijos sukurtą užrakto įrašą.
        TvarkarascioUzraktas.objects.get_or_create(pk=1)
        self.start = (timezone.localtime(self.dabar) + timedelta(days=7)).replace(
            hour=10, minute=0, second=0, microsecond=0)
        self.other = self.naudotojas('treneris2', Naudotojas.Role.TRENERIS)
        self.alt_room = Treniruote.Sale.MAZOJI
        for user in (self.treneris, self.other):
            TrenerioGalimasLaikas.objects.create(treneris=user,
                pradzia=self.start-timedelta(hours=2), pabaiga=self.start+timedelta(hours=5))
        # Pradinė Duomenys treniruotė taip pat turi patekti į galimą darbo laiką.
        TrenerioGalimasLaikas.objects.create(treneris=self.treneris,
            pradzia=self.t.pradzia-timedelta(minutes=1), pabaiga=self.t.pabaiga+timedelta(minutes=1))
        self.client.force_login(self.admin)

    @staticmethod
    def times(**values):
        result = {}
        for name, value in values.items():
            local = timezone.localtime(value)
            result.update({name+'_0': local.strftime('%Y-%m-%d'), name+'_1': local.strftime('%H:%M')})
        return result

    def data(self, title, start=None, trainer=None, room=None, version=0, **kw):
        return dict(pavadinimas=title, treneris=(trainer or self.treneris).pk,
                    sale=room or self.t.sale, trukme_min=60, vietu_limitas=10,
                    versija=version) | self.times(pradzia=start or self.start) | kw

    def post(self, name, pk=None, data=None, client=None):
        return (client or self.client).post(reverse('tvarkarastis:'+name,
            args=[pk] if pk is not None else None), data or {})

    def proposal(self, t):
        return LaikoPasiulymas.objects.get(treniruote=t)

    def create(self, title='Kontrolinė', **kw):
        self.client.force_login(self.admin)
        r=self.post('kurti', data=self.data(title, **kw))
        self.assertEqual(r.status_code,302, str(r.context['forma'].errors) if r.context else '')
        t=Treniruote.objects.get(pavadinimas=title)
        self.assertEqual(t.busena,Treniruote.Busena.JUODRASTIS)
        self.assertEqual(self.proposal(t).busena,LaikoPasiulymas.Busena.LAUKIA)
        return t

    def edit(self, t, **kw):
        self.client.force_login(self.admin)
        return self.post('redaguoti',t.pk,self.data(t.pavadinimas,version=self.proposal(t).versija,**kw))

    def answer(self,t,decision='patvirtinti',user=None,version=None):
        p=self.proposal(t)
        self.client.force_login(user or p.treneris)
        r=self.post('atsakymas',p.pk,{'versija':p.versija if version is None else version,
                                     'sprendimas':decision,'atsakymas':'Testinis atsakymas'})
        self.client.force_login(self.admin)
        return r

    def approve(self,t):
        self.assertEqual(self.answer(t).status_code,302)
        self.assertEqual(self.proposal(t).busena,LaikoPasiulymas.Busena.PATVIRTINTA)

    def action(self,name,t,confirm=True,version=None):
        self.client.force_login(self.admin)
        p=LaikoPasiulymas.objects.filter(treniruote=t).first()
        payload={'versija':version if version is not None else (p.versija if p else 0)}
        if confirm: payload['patvirtinu']='on'
        return self.post(name,t.pk,payload)

    def publish(self,t):
        self.assertEqual(self.action('paskelbti',t).status_code,302)
        t.refresh_from_db()
        self.assertEqual(t.busena,Treniruote.Busena.PASKELBTA)
        self.assertIsNotNone(t.paskelbta_at)

    def published(self,title='Kontrolinė',**kw):
        t=self.create(title,**kw); self.approve(t); self.publish(t); return t

    def rejected(self,r):
        self.assertEqual(r.status_code,200)
        self.assertTrue(r.context['forma'].errors,'Nėra atmetimo priežasties formoje')


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AdministravimoTestai(TvarkarascioDuomenys,TestCase):
    def setUp(self): self.setup_schedule()

    def test_ta51_trenerio_laiko_crud_ir_admin_perziura(self):
        self.client.force_login(self.treneris)
        start=self.start+timedelta(days=1); end=start+timedelta(hours=2)
        self.assertEqual(self.post('laiko_kurimas',data=self.times(pradzia=start,pabaiga=end)).status_code,302)
        item=TrenerioGalimasLaikas.objects.get(treneris=self.treneris,pradzia=start,pabaiga=end)
        for user in (self.treneris,self.admin):
            self.client.force_login(user)
            r=self.client.get(reverse('tvarkarastis:laikai'))
            self.assertEqual(r.status_code,200)
            self.assertIn(item.pk,{x.pk for x in r.context['laikai']})
        self.client.force_login(self.treneris)
        self.assertEqual(self.post('laiko_redagavimas',item.pk,self.times(pradzia=start,pabaiga=end+timedelta(hours=1))).status_code,302)
        item.refresh_from_db(); self.assertEqual(item.pabaiga,end+timedelta(hours=1))
        self.assertEqual(self.post('laiko_salinimas',item.pk,{'versija':0,'patvirtinu':'on'}).status_code,302)
        self.assertFalse(TrenerioGalimasLaikas.objects.filter(pk=item.pk).exists())

    def test_ta51_neleistini_intervalai_ir_svetimi_irasai(self):
        self.client.force_login(self.treneris)
        start=self.start+timedelta(days=2)
        self.assertEqual(self.post('laiko_kurimas',data=self.times(pradzia=start,pabaiga=start+timedelta(hours=1))).status_code,302)
        self.assertTrue(TrenerioGalimasLaikas.objects.filter(treneris=self.treneris,pradzia=start).exists())
        before=set(TrenerioGalimasLaikas.objects.values_list('pk','pradzia','pabaiga'))
        for mins in (0,-60):
            with self.subTest(mins=mins):
                self.rejected(self.post('laiko_kurimas',data=self.times(pradzia=start,pabaiga=start+timedelta(minutes=mins))))
                self.assertEqual(set(TrenerioGalimasLaikas.objects.values_list('pk','pradzia','pabaiga')),before)
        foreign=TrenerioGalimasLaikas.objects.get(treneris=self.other)
        self.assertEqual(self.post('laiko_redagavimas',foreign.pk,self.times(pradzia=start,pabaiga=start+timedelta(hours=3))).status_code,404)
        self.assertEqual(self.post('laiko_salinimas',foreign.pk,{'versija':0,'patvirtinu':'on'}).status_code,404)
        self.assertEqual(set(TrenerioGalimasLaikas.objects.values_list('pk','pradzia','pabaiga')),before)

    def test_ta51_paskelbtos_treniruotes_laiko_salinti_negalima(self):
        t=self.published()
        interval=TrenerioGalimasLaikas.objects.get(treneris=self.treneris,pradzia__lte=t.pradzia,pabaiga__gte=t.pabaiga)
        self.client.force_login(self.treneris)
        self.rejected(self.post('laiko_salinimas',interval.pk,{'versija':0,'patvirtinu':'on'}))
        self.rejected(self.post('laiko_redagavimas',interval.pk,self.times(pradzia=self.start+timedelta(hours=2),pabaiga=self.start+timedelta(hours=3))))
        interval.refresh_from_db(); self.assertLessEqual(interval.pradzia,t.pradzia)
        self.assertGreaterEqual(interval.pabaiga,t.pabaiga)
        t.refresh_from_db(); self.assertEqual(t.busena,Treniruote.Busena.PASKELBTA)

    def test_ta52_pasiulymo_atmetimas_patvirtinimas_ir_pakeitimas(self):
        t=self.create('Derinimas'); p=self.proposal(t)
        self.assertEqual(self.answer(t,'atmesti').status_code,302)
        self.assertEqual(self.proposal(t).busena,LaikoPasiulymas.Busena.ATMESTA)
        self.rejected(self.action('paskelbti',t))
        self.assertEqual(self.edit(t,start=self.start+timedelta(hours=1)).status_code,302)
        self.assertEqual(self.proposal(t).pradzia,self.start+timedelta(hours=1))
        self.assertEqual(self.answer(t,user=self.other).status_code,404)
        self.assertEqual(self.proposal(t).busena,LaikoPasiulymas.Busena.LAUKIA)
        self.approve(t); version=self.proposal(t).versija
        self.assertEqual(self.edit(t,start=self.start+timedelta(hours=2)).status_code,302)
        p=self.proposal(t); self.assertEqual(p.versija,version+1)
        self.assertEqual(p.busena,LaikoPasiulymas.Busena.LAUKIA); self.assertIsNone(p.atsakyta_at)
        self.rejected(self.answer(t,version=version)); self.rejected(self.action('paskelbti',t))
        self.approve(t); self.publish(t)
        self.assertEqual(t.pradzia,self.start+timedelta(hours=2))

    def test_ta53_kurimas_paskelbimas_ir_matomas_tvarkarastis(self):
        with self.captureOnCommitCallbacks(execute=True):
            t=self.create(); self.approve(t)
            self.rejected(self.action('paskelbti',t,confirm=False))
            t.refresh_from_db(); self.assertEqual(t.busena,Treniruote.Busena.JUODRASTIS)
            self.publish(t)
        for u,url in ((self.a,'rezervacijos:index'),(self.treneris,'tvarkarastis:index')):
            self.client.force_login(u); r=self.client.get(reverse(url))
            self.assertEqual(r.status_code,200); self.assertIn(t.pk,{x.pk for x in r.context['treniruotes']})
        self.assertTrue(any(self.treneris.el_pastas in m.to and 'Paskelbtas tvarkaraštis' in m.body for m in mail.outbox))

    def test_ta53_netinkami_formos_laukai(self):
        self.published()
        for changes in ({'pavadinimas':''},self.times(pradzia=self.dabar-timedelta(days=1)),{'trukme_min':0},{'vietu_limitas':0},{'trukme_min':-1},{'vietu_limitas':-1}):
            with self.subTest(changes=changes):
                before=set(Treniruote.objects.values_list('pk',flat=True))
                self.rejected(self.post('kurti',data=self.data('Netinkama',start=self.start+timedelta(hours=2))|changes))
                self.assertEqual(set(Treniruote.objects.values_list('pk',flat=True)),before)

    def test_ta54_konfliktai_ir_gretimas_laikas(self):
        self.published(); count=Treniruote.objects.count()
        for title,start,trainer,room in [('Trenerio konfliktas',self.start+timedelta(minutes=30),self.treneris,self.alt_room),('Salės konfliktas',self.start+timedelta(minutes=30),self.other,self.t.sale),('Už galimo laiko',self.start+timedelta(days=1),self.treneris,self.t.sale)]:
            with self.subTest(title=title):
                self.rejected(self.post('kurti',data=self.data(title,start,trainer,room)))
                self.assertEqual(Treniruote.objects.count(),count)
        self.published('Gretimas',start=self.start+timedelta(hours=1))

    def test_ta54_galutine_patikra_po_naujo_konflikto(self):
        a=self.create('Pirmoji'); b=self.create('Antroji',trainer=self.other)
        self.approve(a); self.approve(b); self.publish(a)
        self.rejected(self.action('paskelbti',b)); b.refresh_from_db()
        self.assertEqual(b.busena,Treniruote.Busena.JUODRASTIS)

    def test_ta55_rezervuotos_treniruotes_limitas_ir_narystes_ribos(self):
        t=self.published(); c=self.naudotojas('c'); self.naryste(c)
        ids={Rezervacija.objects.create(klientas=u,treniruote=t).pk for u in (self.a,self.b,c)}
        self.rejected(self.edit(t,vietu_limitas=2)); t.refresh_from_db(); self.assertEqual(t.vietu_limitas,10)
        self.assertEqual(self.edit(t,vietu_limitas=3).status_code,302)
        t.refresh_from_db(); self.assertEqual(t.vietu_limitas,10) # kol nepaskelbta
        self.approve(t); self.publish(t); self.assertEqual(t.vietu_limitas,3)
        late=self.start+timedelta(days=40)
        TrenerioGalimasLaikas.objects.create(treneris=self.treneris,pradzia=late-timedelta(hours=1),pabaiga=late+timedelta(hours=3))
        self.rejected(self.edit(t,start=late,vietu_limitas=3)); t.refresh_from_db(); self.assertEqual(t.pradzia,self.start)
        new=self.start+timedelta(hours=2)
        self.assertEqual(self.edit(t,start=new,vietu_limitas=3).status_code,302)
        t.refresh_from_db(); self.assertEqual(t.pradzia,self.start)
        self.approve(t)
        with self.captureOnCommitCallbacks(execute=True): self.publish(t)
        self.assertEqual(t.pradzia,new); self.assertEqual(set(self.aktyvios(t).values_list('pk',flat=True)),ids)
        for u in (self.a,self.b,c,self.treneris):
            with self.subTest(gavejas=u.el_pastas): self.assertTrue(any(u.el_pastas in m.to for m in mail.outbox))

    def test_ta56_atsaukimas_pranesimai_ir_istorija(self):
        t=self.published(); r=Rezervacija.objects.create(klientas=self.a,treniruote=t)
        with self.captureOnCommitCallbacks(execute=True): self.assertEqual(self.action('atsaukti',t).status_code,302)
        t.refresh_from_db(); r.refresh_from_db()
        self.assertEqual(t.busena,Treniruote.Busena.ATSAUKTA); self.assertEqual(r.busena,Rezervacija.Busena.ATSAUKTA)
        for u in (self.a,self.treneris):
            with self.subTest(gavejas=u.el_pastas): self.assertTrue(any(u.el_pastas in m.to for m in mail.outbox))
        self.rejected(self.action('pasalinti',t)); self.assertTrue(Treniruote.objects.filter(pk=t.pk).exists())
        self.assertTrue(Rezervacija.objects.filter(pk=r.pk).exists())
        d=self.create('Be istorijos',start=self.start+timedelta(hours=3)); pk=d.pk
        self.assertEqual(self.action('pasalinti',d).status_code,302)
        self.assertFalse(Treniruote.objects.filter(pk=pk).exists())

    def test_ta33_treniruociu_valdymo_roles(self):
        t=self.published(); p=self.proposal(t)
        for u in (self.a,self.treneris):
            with self.subTest(role=u.role):
                self.client.force_login(u); before=Treniruote.objects.filter(pk=t.pk).values().get(); count=Treniruote.objects.count()
                for name in ('kurti','redaguoti','paskelbti','atsaukti','pasalinti'):
                    pk=None if name=='kurti' else t.pk
                    payload=self.data('Neleistina',start=self.start+timedelta(hours=2),version=p.versija)|{'patvirtinu':'on'}
                    self.assertEqual(self.post(name,pk,payload).status_code,403)
                self.assertEqual(Treniruote.objects.filter(pk=t.pk).values().get(),before); self.assertEqual(Treniruote.objects.count(),count)
                self.assertEqual(self.proposal(t).versija,p.versija)

    def test_ta60_formos_klaida_ir_teisingu_lauku_islaikymas(self):
        self.published(); before=set(Treniruote.objects.values_list('pk',flat=True))
        data=self.data('Išsaugomas pavadinimas',start=self.start+timedelta(hours=2),vietu_limitas=0)
        r=self.post('kurti',data=data); self.rejected(r)
        self.assertEqual(set(Treniruote.objects.values_list('pk',flat=True)),before)
        form=r.context['forma']; self.assertIn('vietu_limitas',form.errors)
        self.assertEqual(form['pavadinimas'].value(),data['pavadinimas']); self.assertNotContains(r,'Traceback (most recent call last)')

    def test_ta61_administratoriaus_treniruotes_auditas(self):
        t=self.create(); self.approve(t)
        with patch('paskyros.laiskai.send_mail',side_effect=OSError('Testinis sutrikimas')) as sender:
            with self.assertLogs('paskyros.laiskai',level='ERROR'), self.captureOnCommitCallbacks(execute=True): self.publish(t)
            self.assertTrue(sender.called)
        entries=VeiksmuZurnalas.objects.filter(vykdytojas=self.admin,objekto_id=t.pk,objekto_tipas='treniruote')
        self.assertTrue(entries.filter(veiksmas=VeiksmuZurnalas.Veiksmas.SUKURTA).exists())
        self.assertTrue(entries.filter(veiksmas=VeiksmuZurnalas.Veiksmas.PAKEISTA).exists())
        self.assertNotIn('Testinis!123456',str(list(entries.values())))


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class VienalaikioPaskelbimoTestas(TvarkarascioDuomenys,TransactionTestCase):
    def setUp(self): self.setup_schedule()

    def test_ta54_vienalaikis_konfliktuojanciu_treniruociu_paskelbimas(self):
        if connection.vendor!='mysql': self.skipTest('BLOCKED: reikalingas MySQL')
        self.published(); a=self.create('Vienalaikė A',start=self.start+timedelta(hours=2)); b=self.create('Vienalaikė B',start=self.start+timedelta(hours=2),trainer=self.other)
        for t in (a,b): self.approve(t)
        inputs=[(t.pk,self.proposal(t).versija) for t in (a,b)]; gate=Barrier(2,timeout=15)
        admin_id=self.admin.pk
        def worker(item):
            close_old_connections()
            try:
                c=Client(); c.force_login(Naudotojas.objects.get(pk=admin_id)); gate.wait()
                return c.post(reverse('tvarkarastis:paskelbti',args=[item[0]]),{'versija':item[1],'patvirtinu':'on'}).status_code
            finally: connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool: statuses=list(pool.map(worker,inputs))
        self.assertCountEqual(statuses,[200,302])
        self.assertEqual(Treniruote.objects.filter(pk__in=[a.pk,b.pk],busena=Treniruote.Busena.PASKELBTA).count(),1)
