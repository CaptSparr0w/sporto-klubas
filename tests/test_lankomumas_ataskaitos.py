"""TA-57, TA-58 ir lankomumo auditas; naudojamos tikros HTTP sąsajos."""
from datetime import timedelta
from django.test import TestCase
from django.core import mail
from rezervacijos.models import Rezervacija
from tvarkarastis.models import Treniruote
from paskyros.models import Naudotojas
from bendra.models import VeiksmuZurnalas
from .pagalbiniai import Duomenys
from .sasaju_sutartis import Sasajos, CONFIG

class LankomumoTestai(Duomenys,Sasajos,TestCase):
    def setUp(self):
        self.paruosti()
        self.client.raise_request_exception=False
        self.old=self.treniruote('Įvykusi',dienos=-1,limitas=10)
        self.r=Rezervacija.objects.create(klientas=self.a,treniruote=self.old)
        self.client.force_login(self.treneris)

    def state(self,r):
        M=self.model('attendance_model'); f=CONFIG['attendance_fields']
        if M is Rezervacija:
            r.refresh_from_db(); return getattr(r,f['state'])
        x=M.objects.filter(**{f['reservation']:r}).first()
        return getattr(x,f['state']) if x else CONFIG['attendance_states']['unmarked']

    def mark(self,r,state):
        result=self.post('attendance',r.pk,data={'busena':state})
        self.no_server_error(result); return result

    def test_ta57_zymejimas_koregavimas_ir_auditas(self):
        s=CONFIG['attendance_states']; self.model('attendance_model')
        before=Rezervacija.objects.count()
        for state in (s['present'],s['absent'],s['unmarked'],s['present']):
            with self.subTest(state=state):
                self.require_success(self.mark(self.r,state)); self.assertEqual(self.state(self.r),state)
        self.assertEqual(Rezervacija.objects.count(),before)
        M=self.model('attendance_model'); f=CONFIG['attendance_fields']
        if M is not Rezervacija: self.assertEqual(M.objects.filter(**{f['reservation']:self.r}).count(),1)
        # Audito objekto ID pagal sutartį gali būti rezervacijos arba lankomumo ID.
        audit_id=self.r.pk if M is Rezervacija else M.objects.get(**{f['reservation']:self.r}).pk
        self.assertTrue(VeiksmuZurnalas.objects.filter(vykdytojas=self.treneris,objekto_id=audit_id,objekto_tipas__iexact='lankomumas').exists(),'Trūksta lankomumo audito')

    def test_ta57_neleistini_lankomumo_veiksmai(self):
        s=CONFIG['attendance_states']; self.model('attendance_model')
        self.require_success(self.mark(self.r,s['present'])); self.assertEqual(self.state(self.r),s['present'])
        other=self.naudotojas('kitas',Naudotojas.Role.TRENERIS)
        foreign=self.treniruote('Svetima',dienos=-2); foreign.treneris=other; foreign.save(update_fields=['treneris'])
        cancelled=self.treniruote('Atšaukta',dienos=-2,busena=Treniruote.Busena.ATSAUKTA)
        rows=[Rezervacija.objects.create(klientas=self.b,treniruote=t) for t in (self.t,foreign,cancelled)]
        rows.append(Rezervacija.objects.create(klientas=self.b,treniruote=self.old,busena=Rezervacija.Busena.ATSAUKTA))
        count=Rezervacija.objects.count()
        for r in rows:
            with self.subTest(reservation=r.pk):
                before=self.state(r); self.mark(r,s['present']); self.assertEqual(self.state(r),before)
        self.client.force_login(self.a); self.mark(self.r,s['absent']); self.assertEqual(self.state(self.r),s['present'])
        self.assertEqual(Rezervacija.objects.count(),count)

    def test_ta58_ataskaitos_skaiciavimas_laikotarpis_ir_prieiga(self):
        M=self.model('attendance_model'); f=CONFIG['attendance_fields']; s=CONFIG['attendance_states']; keys=CONFIG['report_context']
        url=self.url('report'); rows=[self.r]
        for i in range(6):
            u=self.naudotojas(f'ataskaita{i}'); rows.append(Rezervacija.objects.create(klientas=u,treniruote=self.old,busena=Rezervacija.Busena.ATSAUKTA if i==5 else Rezervacija.Busena.AKTYVI))
        # 6 neatšauktos: 4 dalyvavo, 1 nedalyvavo, 1 nepažymėta; 7-ta atšaukta.
        for r,state in zip(rows,[s['present']]*4+[s['absent'],s['unmarked']]):
            self.require_success(self.mark(r,state)); self.assertEqual(self.state(r),state)
        distant=self.treniruote('Už laikotarpio',dienos=-10,limitas=10)
        Rezervacija.objects.create(klientas=self.b,treniruote=distant)
        self.client.force_login(self.admin)
        day=timezone.localdate(self.old.pradzia).isoformat()
        response=self.client.get(url,{'nuo':day,'iki':day})
        report=list(self.context(response,keys['rows']))
        def read(row,k): return row[k] if isinstance(row,dict) else getattr(row,k)
        self.assertEqual({int(read(x,keys['training'])) for x in report},{self.old.pk})
        row=list(report)[0]
        self.assertEqual(float(read(row,keys['fill'])),60.0)
        self.assertEqual(int(read(row,keys['present'])),4)
        self.assertEqual(int(read(row,keys['unmarked'])),1)
        for user in (self.a,self.treneris):
            self.client.force_login(user); self.assert_denied(self.client.get(url,{'nuo':day,'iki':day}))
