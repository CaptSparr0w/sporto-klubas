"""TA-57, TA-58: faktinis lankomumas, auditas ir ataskaitos per HTTP sąsajas."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bendra.models import VeiksmuZurnalas
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija
from tvarkarastis.models import Lankomumas, Treniruote
from .pagalbiniai import Duomenys


class LankomumoTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()
        self.client.raise_request_exception = False
        self.old = self.treniruote('Įvykusi', dienos=-1, limitas=10)
        self.r = Rezervacija.objects.create(klientas=self.a, treniruote=self.old)
        self.client.force_login(self.treneris)

    def url(self, treniruote):
        return reverse('tvarkarastis:lankomumas', args=[treniruote.pk])

    def rows(self, treniruote):
        result = []
        for r in treniruote.rezervacijos.filter(busena=Rezervacija.Busena.AKTYVI).order_by('pk'):
            l = Lankomumas.objects.filter(rezervacija=r).first()
            result.append(dict(rezervacija=r.pk, versija=l.versija if l else 0,
                               zyma=l.zyma if l else Lankomumas.Zyma.NEPAZYMETA))
        return result

    def post_rows(self, treniruote, rows):
        data = {'lankomumas-TOTAL_FORMS': len(rows), 'lankomumas-INITIAL_FORMS': len(rows)}
        for i, row in enumerate(rows):
            for k, v in row.items():
                data[f'lankomumas-{i}-{k}'] = v
        response = self.client.post(self.url(treniruote), data)
        self.assertLess(response.status_code, 500, 'Neapdorota serverio klaida')
        return response

    def state(self, r):
        l = Lankomumas.objects.filter(rezervacija=r).first()
        return l.zyma if l else Lankomumas.Zyma.NEPAZYMETA

    def mark(self, r, state):
        rows = self.rows(r.treniruote)
        self.assertIn(r.pk, [row['rezervacija'] for row in rows])
        for row in rows:
            if row['rezervacija'] == r.pk:
                row['zyma'] = state
        response = self.post_rows(r.treniruote, rows)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.state(r), state)
        return response

    def snapshot(self):
        return (list(Lankomumas.objects.order_by('pk').values()),
                list(Rezervacija.objects.order_by('pk').values()),
                list(VeiksmuZurnalas.objects.order_by('pk').values()))

    def assert_rejected(self, treniruote, rows, status):
        before = self.snapshot()
        response = self.post_rows(treniruote, rows)
        self.assertEqual(response.status_code, status)
        if status == 200:
            self.assertTrue(response.context['klaida'] or response.context['formos'].errors
                            and any(response.context['formos'].errors)
                            or response.context['formos'].non_form_errors(),
                            'Atmetus duomenis turi būti paaiškinta klaida')
        self.assertEqual(self.snapshot(), before, 'Neleistinas veiksmas pakeitė duomenis ar auditą')

    def test_ta57_zymejimas_koregavimas_ir_auditas(self):
        z = Lankomumas.Zyma
        before = list(Rezervacija.objects.order_by('pk').values())
        self.assertEqual(self.client.get(self.url(self.old)).status_code, 200)
        for version, state in enumerate((z.DALYVAVO, z.NEDALYVAVO, z.NEPAZYMETA, z.DALYVAVO), 1):
            self.mark(self.r, state)
            l = Lankomumas.objects.get(rezervacija=self.r)
            self.assertEqual(l.versija, version)
            self.assertEqual(l.treneris_id, self.treneris.pk)
            self.assertIsNotNone(l.zymeta_at)
            audit = VeiksmuZurnalas.objects.filter(vykdytojas=self.treneris,
                objekto_tipas='lankomumas', objekto_id=l.pk)
            self.assertEqual(audit.count(), version)
            self.assertTrue(audit.filter(veiksmas='sukurta' if version == 1 else 'pakeista',
                                         veiksmo_laikas__isnull=False).exists())
        self.assertEqual(Lankomumas.objects.filter(rezervacija=self.r).count(), 1)
        self.assertEqual(list(Rezervacija.objects.order_by('pk').values()), before)
        unchanged = self.snapshot()
        self.mark(self.r, z.DALYVAVO)
        self.assertEqual(self.snapshot(), unchanged, 'Pakartotinis žymėjimas dubliuoja duomenis ar auditą')

    def test_ta57_neleistini_lankomumo_veiksmai(self):
        z = Lankomumas.Zyma
        self.mark(self.r, z.DALYVAVO)
        other = self.naudotojas('kitas', Naudotojas.Role.TRENERIS)
        foreign = self.treniruote('Svetima', dienos=-2)
        foreign.treneris = other
        foreign.save(update_fields=['treneris'])
        cancelled = self.treniruote('Atšaukta', dienos=-2, busena=Treniruote.Busena.ATSAUKTA)
        for t, status in ((self.t, 200), (foreign, 404), (cancelled, 404)):
            r = Rezervacija.objects.create(klientas=self.b, treniruote=t)
            self.assert_rejected(t, [dict(rezervacija=r.pk, versija=0, zyma=z.DALYVAVO)], status)
        r_cancelled = Rezervacija.objects.create(klientas=self.b, treniruote=self.old,
                                                busena=Rezervacija.Busena.ATSAUKTA)
        # Sąmoningai siunčiamas visas aktyvių dalyvių sąrašas ir papildomas neteisėtas įrašas.
        valid = self.rows(self.old)
        self.assert_rejected(self.old, valid + [dict(rezervacija=r_cancelled.pk, versija=0,
                                                     zyma=z.DALYVAVO)], 200)
        # Pasenusi versija neturi pakeisti jau išsaugotos žymos.
        stale = [dict(rezervacija=self.r.pk, versija=0, zyma=z.NEDALYVAVO)]
        self.assert_rejected(self.old, stale, 200)
        for user in (self.a, self.admin):
            self.client.force_login(user)
            self.assert_rejected(self.old, [dict(valid[0], zyma=z.NEDALYVAVO)], 403)
        self.assertEqual(self.state(self.r), z.DALYVAVO)

    def test_ta58_ataskaitos_skaiciavimas_laikotarpis_ir_prieiga(self):
        z = Lankomumas.Zyma
        rows = [self.r]
        for i in range(6):
            u = self.naudotojas(f'ataskaita{i}')
            rows.append(Rezervacija.objects.create(klientas=u, treniruote=self.old,
                busena=Rezervacija.Busena.ATSAUKTA if i == 5 else Rezervacija.Busena.AKTYVI))
        states = dict(zip([r.pk for r in rows[:6]], [z.DALYVAVO]*4 + [z.NEDALYVAVO, z.NEPAZYMETA]))
        payload = self.rows(self.old)
        for row in payload:
            row['zyma'] = states[row['rezervacija']]
        self.assertEqual(self.post_rows(self.old, payload).status_code, 302)
        for r in rows[:6]:
            self.assertEqual(self.state(r), states[r.pk])
        distant = self.treniruote('Už laikotarpio', dienos=-10, limitas=10)
        Rezervacija.objects.create(klientas=self.b, treniruote=distant)
        self.client.force_login(self.admin)
        day = timezone.localdate(self.old.pradzia).isoformat()
        url = reverse('tvarkarastis:ataskaitos')
        response = self.client.get(url, {'nuo': day, 'iki': day})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['galioja'])
        report = response.context['eilutes']
        self.assertEqual([r['treniruote'].pk for r in report], [self.old.pk])
        row = report[0]
        for field, expected in {'rezervaciju': 7, 'aktyviu': 6, 'atsauktu': 1,
                                'laisvos': 4, 'uzpildymas': Decimal('60.00'),
                                'dalyvavo': 4, 'nedalyvavo': 1, 'nepazymeta': 1}.items():
            self.assertEqual(row[field], expected, f'Neteisingas ataskaitos laukas: {field}')
        self.assertTrue(row['vertinama'])
        summary = response.context['suvestine']
        for field, expected in {'treniruociu': 1, 'rezervaciju': 7, 'aktyviu': 6,
                                'atsauktu': 1, 'vietu': 10, 'uzimtu': 6,
                                'uzpildymas': Decimal('60.00'), 'dalyvavo': 4,
                                'nedalyvavo': 1, 'nepazymeta': 1}.items():
            self.assertEqual(summary[field], expected, f'Neteisingas suvestinės laukas: {field}')
        for user in (self.a, self.treneris):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url, {'nuo': day, 'iki': day}).status_code, 403)
