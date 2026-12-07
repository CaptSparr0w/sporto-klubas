import csv
import io
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from bendra.models import VeiksmuZurnalas
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija
from .ataskaitos import sudaryti_ataskaita
from .models import Lankomumas, Treniruote
from .services import saugoti_lankomuma


class LankomumoIrAtaskaituTestai(TestCase):
    @classmethod
    def setUpTestData(cls):
        def user(name, role):
            return Naudotojas.objects.create_user(name+'@test.lt', vardas=name, pavarde='Testas',
                role=role, paskyros_busena=Naudotojas.Busena.PATVIRTINTA)
        cls.treneris = user('Jonas', 'treneris')
        cls.kitas = user('Egle', 'treneris')
        cls.admin = user('Admin', 'administratorius')
        cls.klientai = [user('Klientas'+str(i), 'klientas') for i in range(4)]
        cls.dabar = timezone.now()
        cls.pradzia = timezone.localtime(cls.dabar-timedelta(days=2)).replace(hour=18, minute=30, second=0, microsecond=0)
        def training(name, **kw):
            data = dict(treneris=cls.treneris, pavadinimas=name, sale='jogos', pradzia=cls.pradzia,
                        trukme_min=60, vietu_limitas=10, busena='paskelbta')
            data.update(kw)
            return Treniruote.objects.create(**data)
        cls.baigta = training('Vakarinė joga')
        cls.busima = training('Būsima jėga', treneris=cls.kitas, sale='mazoji',
                             pradzia=cls.dabar+timedelta(days=2), vietu_limitas=20)
        cls.atsaukta = training('Atšaukta treniruotė', busena='atsaukta', vietu_limitas=100)
        cls.juodrastis = training('Juodraštis', busena='juodrastis', vietu_limitas=100)
        cls.rezervacijos = [Rezervacija.objects.create(treniruote=cls.baigta, klientas=k) for k in cls.klientai[:3]]
        cls.atmesta = Rezervacija.objects.create(treniruote=cls.baigta, klientas=cls.klientai[3], busena='atsaukta')
        Rezervacija.objects.create(treniruote=cls.busima, klientas=cls.klientai[0])
        atsaukta_r = Rezervacija.objects.create(treniruote=cls.atsaukta, klientas=cls.klientai[0], busena='atsaukta')
        for r, zyma in [(cls.rezervacijos[0], 'dalyvavo'), (cls.rezervacijos[1], 'nedalyvavo'),
                         (cls.atmesta, 'dalyvavo'), (atsaukta_r, 'dalyvavo')]:
            Lankomumas.objects.create(rezervacija=r, zyma=zyma, treneris=cls.treneris)

    def duomenys(self, t=None):
        t = t or self.baigta
        return [dict(rezervacija=r.pk, versija=r.lankomumas.versija if hasattr(r, 'lankomumas') else 0,
                     zyma=r.lankomumas.zyma if hasattr(r, 'lankomumas') else 'nepazymeta')
                for r in t.rezervacijos.filter(busena='aktyvi').order_by('pk')]

    def post_data(self, rows):
        data = {'lankomumas-TOTAL_FORMS':len(rows), 'lankomumas-INITIAL_FORMS':len(rows)}
        for i, row in enumerate(rows):
            for k, v in row.items():
                data[f'lankomumas-{i}-{k}'] = v
        return data

    def test_registravimas_koregavimas_ir_auditas(self):
        rows = self.duomenys()
        rows[2]['zyma'] = 'dalyvavo'
        self.assertEqual(saugoti_lankomuma(self.treneris, self.baigta.pk, rows), 1)
        l = Lankomumas.objects.get(rezervacija=self.rezervacijos[2])
        self.assertEqual((l.zyma, l.treneris, l.versija), ('dalyvavo', self.treneris, 1))
        self.assertIsNotNone(l.zymeta_at)
        rows = self.duomenys()
        rows[2]['zyma'] = 'nedalyvavo'
        saugoti_lankomuma(self.treneris, self.baigta.pk, rows)
        l.refresh_from_db()
        self.assertEqual((l.zyma, l.versija), ('nedalyvavo', 2))
        rows = self.duomenys()
        rows[2]['zyma'] = 'nepazymeta'
        saugoti_lankomuma(self.treneris, self.baigta.pk, rows)
        l.refresh_from_db()
        self.assertEqual((l.zyma, l.versija), ('nepazymeta', 3))
        actions = VeiksmuZurnalas.objects.filter(objekto_tipas='lankomumas', objekto_id=l.pk, vykdytojas=self.treneris)
        self.assertEqual(actions.filter(veiksmas='sukurta').count(), 1)
        self.assertEqual(actions.filter(veiksmas='pakeista').count(), 2)

    def test_nepakeistos_zymos_nedubliuoja_audito(self):
        self.assertEqual(saugoti_lankomuma(self.treneris, self.baigta.pk, self.duomenys()), 0)
        self.assertFalse(VeiksmuZurnalas.objects.exists())
        self.assertFalse(Lankomumas.objects.filter(rezervacija=self.rezervacijos[2]).exists())

    def test_negalima_zymeti_iki_pabaigos(self):
        for start in [self.dabar+timedelta(hours=1), self.dabar-timedelta(minutes=30)]:
            with self.subTest(start=start):
                Treniruote.objects.filter(pk=self.baigta.pk).update(pradzia=start)
                with self.assertRaisesMessage(ValidationError, 'pasibaigus'):
                    saugoti_lankomuma(self.treneris, self.baigta.pk, self.duomenys())

    def test_zymeti_galima_tiksliai_pasibaigus(self):
        with patch('tvarkarastis.services.timezone.now', return_value=self.baigta.pabaiga):
            self.assertEqual(saugoti_lankomuma(self.treneris, self.baigta.pk, self.duomenys()), 0)

    def test_atsauktos_ir_juodrascio_treniruotes_nezymimos(self):
        for t in (self.atsaukta, self.juodrastis):
            with self.subTest(t=t.pk), self.assertRaises(ValidationError):
                saugoti_lankomuma(self.treneris, t.pk, [])

    def test_svetimos_atsauktos_dubliuotos_ir_praleistos_rezervacijos(self):
        for kind in ('svetima', 'atsaukta', 'dubliuota', 'praleista'):
            rows = self.duomenys()
            if kind == 'svetima':
                rows[0]['rezervacija'] = self.busima.rezervacijos.get().pk
            elif kind == 'atsaukta':
                rows[0]['rezervacija'] = self.atmesta.pk
            elif kind == 'dubliuota':
                rows[1]['rezervacija'] = rows[0]['rezervacija']
            else:
                rows.pop()
            with self.subTest(kind=kind), self.assertRaisesMessage(ValidationError, 'Dalyvių sąrašas'):
                saugoti_lankomuma(self.treneris, self.baigta.pk, rows)
        self.assertFalse(VeiksmuZurnalas.objects.exists())

    def test_sena_versija_neleidzia_dalinio_issaugojimo(self):
        rows = self.duomenys()
        rows[0]['zyma'] = 'nedalyvavo'
        rows[1]['versija'] = 0
        with self.assertRaisesMessage(ValidationError, 'pasikeitė'):
            saugoti_lankomuma(self.treneris, self.baigta.pk, rows)
        self.rezervacijos[0].lankomumas.refresh_from_db()
        self.assertEqual(self.rezervacijos[0].lankomumas.zyma, 'dalyvavo')
        self.assertFalse(VeiksmuZurnalas.objects.exists())

    def test_audito_klaida_atsaukia_visus_pakeitimus(self):
        rows = self.duomenys()
        rows[0]['zyma'] = 'nedalyvavo'
        with patch('tvarkarastis.services.registruoti_veiksma', side_effect=RuntimeError('testas')):
            with self.assertRaises(RuntimeError):
                saugoti_lankomuma(self.treneris, self.baigta.pk, rows)
        self.assertEqual(Lankomumas.objects.get(rezervacija=self.rezervacijos[0]).zyma, 'dalyvavo')

    def test_lankomumo_puslapis_ir_post(self):
        self.client.force_login(self.treneris)
        url = reverse('tvarkarastis:lankomumas', args=[self.baigta.pk])
        r = self.client.get(url)
        self.assertContains(r, '18:30')
        self.assertContains(r, 'Klientas0 Testas')
        self.assertNotContains(r, 'Klientas3 Testas')
        self.assertEqual(Lankomumas.objects.count(), 4)
        rows = self.duomenys()
        rows[2]['zyma'] = 'dalyvavo'
        self.assertEqual(self.client.post(url, self.post_data(rows)).status_code, 302)
        self.assertEqual(Lankomumas.objects.get(rezervacija=self.rezervacijos[2]).zyma, 'dalyvavo')

    def test_lankomumo_formos_sugadinimas_rodo_klaida(self):
        self.client.force_login(self.treneris)
        url = reverse('tvarkarastis:lankomumas', args=[self.baigta.pk])
        for data in ({}, self.post_data([{'rezervacija':self.rezervacijos[0].pk, 'versija':1, 'zyma':'neteisinga'}])):
            self.assertEqual(self.client.post(url, data).status_code, 200)
        self.assertFalse(VeiksmuZurnalas.objects.exists())

    def test_prieigos_teises_ir_csrf(self):
        url = reverse('tvarkarastis:lankomumas', args=[self.baigta.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        for user, status in [(self.kitas, 404), (self.admin, 403), (self.klientai[0], 403)]:
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, status)
            self.assertEqual(self.client.post(url, self.post_data(self.duomenys())).status_code, status)
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.treneris)
        self.assertEqual(c.post(url, self.post_data(self.duomenys())).status_code, 403)
        self.client.force_login(self.treneris)
        self.assertEqual(self.client.get(reverse('tvarkarastis:lankomumas', args=[self.atsaukta.pk])).status_code, 404)

    def test_ataskaitos_skaiciai_ir_svertinis_uzpildymas(self):
        # Visos suvestinės ir diagramos gaunamos viena užklausa, be N+1.
        with self.assertNumQueries(1):
            a = sudaryti_ataskaita(Treniruote.objects.all(), {})
        s = a['suvestine']
        self.assertEqual((s['rezervaciju'], s['aktyviu'], s['atsauktu']), (6,4,2))
        self.assertEqual((s['dalyvavo'],s['nedalyvavo'],s['nepazymeta'],s['dar_nevertinama']), (1,1,1,1))
        self.assertEqual((s['vietu'],s['uzimtu'],s['uzpildymas']), (30,4,Decimal('13.33')))
        rows = {r['treniruote'].pk:r for r in a['eilutes']}
        self.assertEqual(rows[self.baigta.pk]['uzpildymas'],30)
        self.assertIsNone(rows[self.atsaukta.pk]['uzpildymas'])
        self.assertFalse(rows[self.busima.pk]['vertinama'])
        self.assertEqual(len(a['treneriai']),2)

    def test_ataskaitos_filtrai_ir_rikiavimas(self):
        self.client.force_login(self.admin)
        url = reverse('tvarkarastis:ataskaitos')
        d = timezone.localdate(self.pradzia).isoformat()
        r = self.client.get(url, dict(nuo=d,iki=d,treneris=self.treneris.pk,sale='jogos',busena='paskelbta',pavadinimas='joga'))
        self.assertEqual([x['treniruote'].pk for x in r.context['eilutes']], [self.baigta.pk])
        for filters, expected in [({'etapas':'busimos'},[self.busima.pk]),
            ({'lankomumas':'nepazymeta'},[self.baigta.pk]),
            ({'lankomumas':'dalyvavo'},[self.baigta.pk]),
            ({'uzpildymas_nuo':20,'uzpildymas_iki':40},[self.baigta.pk])]:
            with self.subTest(filters=filters):
                r = self.client.get(url, filters)
                self.assertEqual([x['treniruote'].pk for x in r.context['eilutes']],expected)
        r = self.client.get(url, {'rikiavimas':'uzpildymas'})
        self.assertEqual(r.context['eilutes'][0]['treniruote'].pk,self.baigta.pk)

    def test_neteisingi_filtrai_nerodo_duomenu_ir_neeksportuoja(self):
        self.client.force_login(self.admin)
        url = reverse('tvarkarastis:ataskaitos')
        for filters in [{'nuo':'2030-01-01','iki':'2000-01-01'}, {'uzpildymas_nuo':80,'uzpildymas_iki':20}, {'sale':'svetima'}]:
            with self.subTest(filters=filters):
                r = self.client.get(url, {**filters, 'formatas':'csv'})
                self.assertContains(r,'Ataskaita nesugeneruota')
                self.assertFalse(r.context['eilutes'])
                self.assertNotIn('Content-Disposition',r)

    def test_ataskaitos_diagramos_csv_ir_formuliu_apsauga(self):
        self.client.force_login(self.admin)
        url = reverse('tvarkarastis:ataskaitos')
        r = self.client.get(url)
        self.assertContains(r,'Diagramos pagal trenerį')
        self.assertContains(r,'value="30.00"')
        self.assertNotContains(r,'value="30,00"')
        self.assertContains(r,'Nepažymėta')
        Treniruote.objects.filter(pk=self.baigta.pk).update(pavadinimas='=SUM(1+1)')
        r = self.client.get(url, {'treneris':self.treneris.pk,'busena':'paskelbta','formatas':'csv'})
        self.assertTrue(r['Content-Type'].startswith('text/csv'))
        table = list(csv.reader(io.StringIO(r.content.decode('utf-8-sig')),delimiter=';'))
        self.assertEqual(len(table),2)
        self.assertEqual(table[1][0],"'=SUM(1+1)")
        self.assertTrue(table[1][1].endswith('18:30'))
        self.assertEqual(table[1][-3:],['1','1','1'])

    def test_ataskaitu_teises_ir_zurnalo_integracija(self):
        for user in [self.treneris,self.kitas,self.klientai[0]]:
            self.client.force_login(user)
            for suffix in ('','?formatas=csv'):
                self.assertEqual(self.client.get(reverse('tvarkarastis:ataskaitos')+suffix).status_code,403)
        rows = self.duomenys()
        rows[2]['zyma'] = 'dalyvavo'
        saugoti_lankomuma(self.treneris,self.baigta.pk,rows)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('tvarkarastis:zurnalas')),'lankomumas')

    def test_admin_laisvos_vietos(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('tvarkarastis:index'))
        self.assertContains(r,'Laisvos vietos')
        counts = {t.pk:t.laisvos_vietos for t in r.context['treniruotes']}
        self.assertEqual(counts[self.baigta.pk],7)
        self.assertEqual(counts[self.busima.pk],19)
        self.assertIsNone(counts[self.atsaukta.pk])
        self.assertIsNone(counts[self.juodrastis.pk])

    def test_tuscia_ataskaita(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('tvarkarastis:ataskaitos'), {'pavadinimas':'Nėra tokios'})
        self.assertContains(r,'Pagal pasirinktus filtrus duomenų nėra')
        self.assertEqual(r.context['suvestine']['uzpildymas'],0)
        self.assertFalse(r.context['treneriai'])
