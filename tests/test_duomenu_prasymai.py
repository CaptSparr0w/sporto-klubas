"""TA-59 – duomenų subjekto prašymų registravimas ir teisės."""
from django.test import TestCase
from django.utils import timezone
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija
from narystes.models import Naryste
from .pagalbiniai import Duomenys
from .sasaju_sutartis import Sasajos, CONFIG

class DuomenuPrasymuTestai(Duomenys,Sasajos,TestCase):
    def setUp(self):
        self.paruosti(); self.client.force_login(self.admin); self.client.raise_request_exception=False

    def create_request(self,kind):
        M=self.model('request_model'); f=CONFIG['request_fields']
        old=set(M.objects.values_list('pk',flat=True))
        self.require_success(self.post('request_create',data={f['client']:self.a.pk,f['type']:kind}))
        created=M.objects.exclude(pk__in=old)
        self.assertEqual(created.count(),1,'Prašymas neišsaugotas; tikrinti ir formos laukų susiejimą')
        p=created.get(); self.assertEqual(getattr(p,f['client']).pk,self.a.pk); self.assertEqual(getattr(p,f['type']),kind)
        return p

    def test_ta59_visu_tipu_prasymai_ir_uzbaigimas(self):
        # Jei modelio nėra, praleidžiamas vienas metodas, o ne kiekvienas subTest.
        self.model('request_model')
        self.url('request_create'); self.url('request_list')
        f=CONFIG['request_fields']; ids=[]
        for kind in CONFIG['request_types']:
            with self.subTest(kind=kind):
                p=self.create_request(kind); ids.append(p.pk)
                data={f['state']:CONFIG['request_completed_state'],f['result']:'Testinis atsakymas',f['completed']:timezone.localdate().isoformat()}
                self.require_success(self.post('request_edit',p.pk,data=data)); p.refresh_from_db()
                self.assertEqual(getattr(p,f['state']),CONFIG['request_completed_state'])
                self.assertEqual(getattr(p,f['result']),'Testinis atsakymas')
                self.assertIsNotNone(getattr(p,f['completed']))
        self.assertEqual(set(ids),self.listed_ids(self.client.get(self.url('request_list')),'request_list'))

    def test_ta59_prasymo_istrinti_registravimas_netrina_duomenu(self):
        r=Rezervacija.objects.create(klientas=self.a,treniruote=self.t); n=Naryste.objects.get(klientas=self.a)
        self.create_request(CONFIG['request_types'][2])
        self.assertTrue(Naudotojas.objects.filter(pk=self.a.pk).exists())
        self.assertTrue(Naryste.objects.filter(pk=n.pk).exists()); self.assertTrue(Rezervacija.objects.filter(pk=r.pk).exists())

    def test_ta59_neadministratorius_negali_skaityti_ar_keisti(self):
        M=self.model('request_model'); f=CONFIG['request_fields']; p=self.create_request(CONFIG['request_types'][0]); before=M.objects.filter(pk=p.pk).values().get()
        for u in (self.a,self.treneris):
            with self.subTest(role=u.role):
                self.client.force_login(u); self.assert_denied(self.client.get(self.url('request_list')))
                self.assert_denied(self.client.get(self.url('request_edit',p.pk)))
                self.assert_denied(self.post('request_edit',p.pk,data={f['state']:CONFIG['request_completed_state'],f['result']:'Neleistina'}))
                self.assertEqual(M.objects.filter(pk=p.pk).values().get(),before)
                count=M.objects.count(); self.assert_denied(self.post('request_create',data={f['client']:self.a.pk,f['type']:CONFIG['request_types'][0]})); self.assertEqual(M.objects.count(),count)
