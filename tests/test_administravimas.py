"""TA-51–56 ir TA-60/61. Vykdomi per tikrąsias HTTP sąsajas, ne ORM pakaitalą."""
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.core import mail
from django.db import connection, connections, close_old_connections
from django.test import TestCase, TransactionTestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from tvarkarastis.models import Treniruote, TrenerioGalimasLaikas
from rezervacijos.models import Rezervacija
from paskyros.models import Naudotojas
from bendra.models import VeiksmuZurnalas
from .pagalbiniai import Duomenys
from .sasaju_sutartis import Sasajos, CONFIG

class TvarkarascioDuomenys(Duomenys,Sasajos):
    def setup_schedule(self):
        self.paruosti()
        self.start = (timezone.localtime(self.dabar)+timedelta(days=7)).replace(hour=10,minute=0,second=0,microsecond=0)
        self.other=self.naudotojas('treneris2',Naudotojas.Role.TRENERIS)
        self.alt_room=next((v for v,l in Treniruote.Sale.choices if v!=self.t.sale),None)
        for user in (self.treneris,self.other):
            TrenerioGalimasLaikas.objects.create(treneris=user,pradzia=self.start-timedelta(hours=2),pabaiga=self.start+timedelta(hours=5))
        self.client.force_login(self.admin)
        self.client.raise_request_exception=False

    def dt(self, value):
        return timezone.localtime(value).strftime('%Y-%m-%dT%H:%M')

    def training_data(self, title, start=None, **kw):
        return dict(pavadinimas=title,treneris=self.treneris.pk,sale=self.t.sale,
                    pradzia=self.dt(start or self.start),trukme_min=60,vietu_limitas=10) | kw

    def draft(self, title, start=None, trainer=None, room=None):
        return Treniruote.objects.create(pavadinimas=title,treneris=trainer or self.treneris,
            sale=room or self.t.sale,pradzia=start or self.start,trukme_min=60,vietu_limitas=10,busena=Treniruote.Busena.JUODRASTIS)

    def publish(self, t, client=None):
        r=self.post('publish',t.pk,client=client)
        self.no_server_error(r)
        t.refresh_from_db()
        return r

    def rejected_publish(self,t):
        self.publish(t)
        self.assertNotEqual(t.busena,Treniruote.Busena.PASKELBTA,'Konfliktuojanti treniruotė paskelbta')

    def approve(self,t,required=True):
        if not CONFIG.get('publish_requires_proposal',True): return True
        P=self.model('proposal_model'); f=CONFIG['proposal_fields']; states=CONFIG['proposal_states']
        self.client.force_login(self.admin)
        self.no_server_error(self.post('proposal',t.pk,data={'pradzia':self.dt(t.pradzia)}))
        obj=P.objects.filter(**{f['training']:t}).order_by('-pk').first()
        if obj is None:
            if required: self.fail('Tinkamas laiko pasiūlymas neišsaugotas')
            return False
        self.client.force_login(t.treneris)
        self.no_server_error(self.post('proposal_answer',obj.pk,data={'busena':states['accepted']}))
        obj.refresh_from_db(); self.client.force_login(self.admin)
        approved=getattr(obj,f['state'])==states['accepted']
        if required: self.assertTrue(approved,'Trenerio patvirtinimas neišsaugotas')
        return approved

    def create_published(self,title='Kontrolinė treniruotė'):
        self.require_success(self.post('create',data=self.training_data(title)))
        t=Treniruote.objects.filter(pavadinimas=title).first()
        self.assertIsNotNone(t,'Tinkama treniruotė nesukurta; patikrinti ir formos laukų sutartį')
        self.approve(t); self.publish(t)
        self.assertEqual(t.busena,Treniruote.Busena.PASKELBTA,'Tinkama treniruotė nepaskelbta')
        return t

@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AdministravimoTestai(TvarkarascioDuomenys,TestCase):
    def setUp(self): self.setup_schedule()

    def test_ta51_trenerio_laiko_crud_ir_admin_perziura(self):
        for op,args in [('laikas_create',()),('laikai',()),('admin_laikai',())]: self.url(op,*args)
        self.client.force_login(self.treneris)
        start=self.start+timedelta(days=1); end=start+timedelta(hours=2)
        self.require_success(self.post('laikas_create',data={'pradzia':self.dt(start),'pabaiga':self.dt(end)}))
        q=TrenerioGalimasLaikas.objects.filter(treneris=self.treneris,pradzia=start,pabaiga=end)
        self.assertEqual(q.count(),1,'Tinkamas intervalas neišsaugotas')
        t=q.get()
        self.assertIn(t.pk,self.listed_ids(self.client.get(self.url('laikai')),'laikai'))
        self.client.force_login(self.admin)
        self.assertIn(t.pk,self.listed_ids(self.client.get(self.url('admin_laikai')),'admin_laikai'))
        self.client.force_login(self.treneris)
        self.require_success(self.post('laikas_edit',t.pk,data={'pradzia':self.dt(start),'pabaiga':self.dt(end+timedelta(hours=1))}))
        t.refresh_from_db(); self.assertEqual(t.pabaiga,end+timedelta(hours=1))
        self.require_success(self.post('laikas_delete',t.pk))
        self.assertFalse(TrenerioGalimasLaikas.objects.filter(pk=t.pk).exists())

    def test_ta51_neleistini_intervalai_ir_svetimi_irasai(self):
        self.client.force_login(self.treneris)
        start=self.start+timedelta(days=2)
        # Teigiama kontrolė: forma ir sąsaja turi tikrai veikti.
        self.require_success(self.post('laikas_create',data={'pradzia':self.dt(start),'pabaiga':self.dt(start+timedelta(hours=1))}))
        self.assertTrue(TrenerioGalimasLaikas.objects.filter(treneris=self.treneris,pradzia=start).exists())
        before=set(TrenerioGalimasLaikas.objects.values_list('pk','pradzia','pabaiga'))
        for mins in (0,-60):
            with self.subTest(mins=mins):
                self.no_server_error(self.post('laikas_create',data={'pradzia':self.dt(start+timedelta(days=1)),'pabaiga':self.dt(start+timedelta(days=1,minutes=mins))}))
                self.assertEqual(set(TrenerioGalimasLaikas.objects.values_list('pk','pradzia','pabaiga')),before)
        foreign=TrenerioGalimasLaikas.objects.get(treneris=self.other)
        self.no_server_error(self.post('laikas_edit',foreign.pk,data={'pradzia':self.dt(start),'pabaiga':self.dt(start+timedelta(hours=3))}))
        self.no_server_error(self.post('laikas_delete',foreign.pk))
        self.assertEqual(set(TrenerioGalimasLaikas.objects.values_list('pk','pradzia','pabaiga')),before)

    def test_ta51_paskelbtos_treniruotes_laiko_salinti_negalima(self):
        t=self.create_published(); interval=TrenerioGalimasLaikas.objects.get(treneris=self.treneris)
        self.client.force_login(self.treneris)
        self.no_server_error(self.post('laikas_delete',interval.pk))
        self.assertTrue(TrenerioGalimasLaikas.objects.filter(pk=interval.pk).exists())
        t.refresh_from_db(); self.assertEqual(t.busena,Treniruote.Busena.PASKELBTA)

    def test_ta52_pasiulymo_atmetimas_patvirtinimas_ir_pakeitimas(self):
        P=self.model('proposal_model'); f=CONFIG['proposal_fields']; states=CONFIG['proposal_states']
        t=self.draft('Derinimas'); self.url('proposal',t.pk)
        def propose(start):
            self.client.force_login(self.admin)
            self.require_success(self.post('proposal',t.pk,data={'pradzia':self.dt(start)}))
            obj=P.objects.filter(**{f['training']:t}).order_by('-pk').first()
            self.assertIsNotNone(obj,'Pasiūlymas neišsaugotas'); self.assertEqual(getattr(obj,f['start']),start)
            return obj
        def answer(p,user,state):
            self.client.force_login(user)
            self.no_server_error(self.post('proposal_answer',p.pk,data={'busena':state})); p.refresh_from_db()
        p=propose(self.start); answer(p,self.treneris,states['rejected']); self.assertEqual(getattr(p,f['state']),states['rejected'])
        p=propose(self.start+timedelta(hours=1)); old=getattr(p,f['state'])
        answer(p,self.other,states['accepted']); self.assertEqual(getattr(p,f['state']),old)
        answer(p,self.treneris,states['accepted']); self.assertEqual(getattr(p,f['state']),states['accepted'])
        p=propose(self.start+timedelta(hours=2)); self.assertNotEqual(getattr(p,f['state']),states['accepted'])
        self.client.force_login(self.admin); self.rejected_publish(t)
        answer(p,self.treneris,states['accepted']); self.client.force_login(self.admin); self.publish(t)
        self.assertEqual(t.busena,Treniruote.Busena.PASKELBTA)

    def test_ta53_kurimas_paskelbimas_ir_matomas_tvarkarastis(self):
        t=self.create_published(); self.client.force_login(self.a)
        r=self.client.get(reverse('rezervacijos:index')); self.assertEqual(r.status_code,200)
        self.assertIn(t.pk,{x.pk for x in r.context['treniruotes']})
        self.client.force_login(self.treneris)
        self.assertIn(t.pk,self.listed_ids(self.client.get(self.url('trainer_list')),'trainer_list'))

    def test_ta53_netinkami_formos_laukai(self):
        self.create_published()
        for i,changes in enumerate(({'pavadinimas':''},{'pradzia':self.dt(self.dabar-timedelta(days=1))},{'trukme_min':0},{'vietu_limitas':0},{'trukme_min':-1},{'vietu_limitas':-1})):
            with self.subTest(changes=changes):
                title=f'Netinkama {i}'; data=self.training_data(title,self.start+timedelta(hours=2))|changes
                before=set(Treniruote.objects.values_list('pk',flat=True))
                r=self.post('create',data=data); self.no_server_error(r)
                new=Treniruote.objects.exclude(pk__in=before)
                for t in new:
                    self.approve(t,required=False); self.client.force_login(self.admin); self.rejected_publish(t)
                # Jeigu forma atmetė iš karto, tikriname ne tik statusą, bet ir formos klaidas.
                if not new.exists():
                    form=r.context.get('form') if r.context and hasattr(r.context,'get') else None
                    if form is None and r.context:
                        try: form=r.context['form']
                        except KeyError: pass
                    self.assertTrue((form is not None and form.errors) or r.status_code==400,'Nerasta įvesties atmetimo priežastis')

    def test_ta54_konfliktai_ir_gretimas_laikas(self):
        if self.alt_room is None: self.skipTest('BLOCKED: modeliui reikia bent dviejų salių')
        self.create_published()
        for title,start,trainer,room in [('Trenerio konfliktas',self.start+timedelta(minutes=30),self.treneris,self.alt_room),('Salės konfliktas',self.start+timedelta(minutes=30),self.other,self.t.sale),('Už galimo laiko',self.start+timedelta(days=1),self.treneris,self.t.sale)]:
            with self.subTest(title=title):
                t=self.draft(title,start,trainer,room); self.approve(t,required=False); self.client.force_login(self.admin); self.rejected_publish(t)
        t=self.draft('Gretimas',self.start+timedelta(hours=1)); self.approve(t); self.publish(t)
        self.assertEqual(t.busena,Treniruote.Busena.PASKELBTA)

    def test_ta54_galutine_patikra_po_naujo_konflikto(self):
        a=self.draft('Pirmoji',self.start); b=self.draft('Antroji',self.start)
        self.approve(a); self.approve(b)
        self.publish(a); self.assertEqual(a.busena,Treniruote.Busena.PASKELBTA)
        self.rejected_publish(b)

    def test_ta55_rezervuotos_treniruotes_limitas_ir_narystes_ribos(self):
        t=self.create_published(); c=self.naudotojas('c'); self.naryste(c)
        ids={Rezervacija.objects.create(klientas=u,treniruote=t).pk for u in (self.a,self.b,c)}
        def edit(**kw):
            with self.captureOnCommitCallbacks(execute=True):
                r=self.post('edit',t.pk,data=self.training_data(t.pavadinimas,t.pradzia)|kw)
            self.no_server_error(r); t.refresh_from_db()
        edit(vietu_limitas=2); self.assertEqual(t.vietu_limitas,10)
        edit(vietu_limitas=3); self.assertEqual(t.vietu_limitas,3)
        old=t.pradzia
        late=self.start+timedelta(days=40)
        TrenerioGalimasLaikas.objects.create(treneris=self.treneris,pradzia=late-timedelta(hours=1),pabaiga=late+timedelta(hours=3))
        edit(pradzia=self.dt(late),vietu_limitas=3); self.assertEqual(t.pradzia,old)
        new=self.start+timedelta(hours=2)
        mail.outbox.clear()
        edit(pradzia=self.dt(new),vietu_limitas=3); self.assertEqual(t.pradzia,new)
        self.assertEqual(set(self.aktyvios(t).values_list('pk',flat=True)),ids)
        for u in (self.a,self.b,c,self.treneris):
            with self.subTest(gavejas=u.el_pastas): self.assertTrue(any(u.el_pastas in m.to for m in mail.outbox),'Nepranešta apie pakeitimą')

    def test_ta56_atsaukimas_pranesimai_ir_istorija(self):
        t=self.create_published(); r=Rezervacija.objects.create(klientas=self.a,treniruote=t)
        with self.captureOnCommitCallbacks(execute=True): self.require_success(self.post('cancel',t.pk))
        t.refresh_from_db(); r.refresh_from_db(); self.assertEqual(t.busena,Treniruote.Busena.ATSAUKTA)
        self.assertEqual(r.busena,Rezervacija.Busena.ATSAUKTA)
        for u in (self.a,self.treneris):
            with self.subTest(gavejas=u.el_pastas): self.assertTrue(any(u.el_pastas in m.to for m in mail.outbox))
        self.no_server_error(self.post('delete',t.pk)); self.assertTrue(Treniruote.objects.filter(pk=t.pk).exists())
        self.assertTrue(Rezervacija.objects.filter(pk=r.pk).exists())
        d=self.draft('Be istorijos',self.start+timedelta(hours=3)); self.require_success(self.post('delete',d.pk))
        self.assertFalse(Treniruote.objects.filter(pk=d.pk).exists())

    def test_ta33_treniruociu_valdymo_roles(self):
        t=self.create_published()
        for user in (self.a,self.treneris):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assert_denied(self.client.get(self.url('create')))
                self.assert_denied(self.client.get(self.url('edit',t.pk)))
                snapshot=Treniruote.objects.filter(pk=t.pk).values().get()
                count=Treniruote.objects.count()
                self.assert_denied(self.post('create',data=self.training_data('Neleistina',self.start+timedelta(hours=2))))
                self.assert_denied(self.post('edit',t.pk,data=self.training_data('Neleistina')))
                self.assert_denied(self.post('cancel',t.pk))
                self.assert_denied(self.post('delete',t.pk))
                self.assertEqual(Treniruote.objects.filter(pk=t.pk).values().get(),snapshot)
                self.assertEqual(Treniruote.objects.count(),count)

    def test_ta60_formos_klaida_ir_teisingu_lauku_islaikymas(self):
        self.create_published()
        data=self.training_data('Išsaugomas pavadinimas',self.start+timedelta(hours=2),vietu_limitas=0)
        before=set(Treniruote.objects.values_list('pk',flat=True))
        response=self.post('create',data=data); self.no_server_error(response)
        self.assertEqual(set(Treniruote.objects.values_list('pk',flat=True)),before)
        form=self.context(response,CONFIG.get('form_context','form'))
        names=CONFIG['fields'].get('create',{})
        self.assertIn(names.get('vietu_limitas','vietu_limitas'),form.errors)
        self.assertEqual(form[names.get('pavadinimas','pavadinimas')].value(),data['pavadinimas'])
        self.assertNotContains(response,'Traceback (most recent call last)')

    def test_ta61_administratoriaus_treniruotes_auditas(self):
        with self.captureOnCommitCallbacks(execute=True): t=self.create_published()
        entries=VeiksmuZurnalas.objects.filter(vykdytojas=self.admin,objekto_id=t.pk,objekto_tipas__iexact='treniruote')
        self.assertTrue(entries.filter(veiksmas=VeiksmuZurnalas.Veiksmas.SUKURTA).exists(),'Trūksta kūrimo audito')
        self.assertNotIn('Testinis!123456',str(list(entries.values())))

class VienalaikioPaskelbimoTestas(TvarkarascioDuomenys,TransactionTestCase):
    def setUp(self): self.setup_schedule()
    def test_ta54_vienalaikis_konfliktuojanciu_treniruociu_paskelbimas(self):
        if connection.vendor!='mysql': self.skipTest('BLOCKED: reikalingas MySQL')
        # Teigiama kontrolė: galima paskelbti tinkamą treniruotę.
        self.create_published(); a=self.draft('Vienalaikė A',self.start+timedelta(hours=2)); b=self.draft('Vienalaikė B',self.start+timedelta(hours=2))
        for t in (a,b): self.approve(t)
        urls=[self.url('publish',t.pk) for t in (a,b)]; gate=Barrier(2,timeout=15)
        def worker(url):
            close_old_connections()
            try:
                c=Client(raise_request_exception=False); c.force_login(Naudotojas.objects.get(pk=self.admin.pk)); gate.wait(); return c.post(url).status_code
            finally: connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool: statuses=list(pool.map(worker,urls))
        self.assertTrue(all(s<500 for s in statuses),statuses)
        self.assertEqual(Treniruote.objects.filter(pk__in=[a.pk,b.pk],busena=Treniruote.Busena.PASKELBTA).count(),1)
