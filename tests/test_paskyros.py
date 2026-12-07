"""TA-30–35: papildomi, reikalavimais grindžiami integraciniai testai."""
import re
from datetime import timedelta
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from bendra.models import VeiksmuZurnalas
from narystes.models import Naryste, Mokejimas
from paskyros.models import Naudotojas, PaskyrosZetonas
from rezervacijos.models import Rezervacija
from .pagalbiniai import Duomenys

PASSWORD = 'Testinis!123456'

@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PaskyruTestai(Duomenys, TestCase):
    def setUp(self):
        self.paruosti()

    def login(self, u):
        return self.client.post(reverse('paskyros:prisijungimas'),
                                {'el_pastas': u.el_pastas, 'slaptazodis': PASSWORD})

    def admin_form(self, u, **pakeitimai):
        return dict(vardas=u.vardas, pavarde=u.pavarde, el_pastas=u.el_pastas,
                    role=u.role, paskyros_busena=u.paskyros_busena,
                    telefonas=u.telefonas) | pakeitimai

    def reset_url(self, u):
        self.client.post(reverse('paskyros:slaptazodzio_priminimas'), {'el_pastas': u.el_pastas})
        self.assertTrue(mail.outbox, 'Atkūrimo laiškas negautas')
        match = re.search(r'https?://testserver(/[^\s<>]+)', mail.outbox[-1].body)
        self.assertIsNotNone(match, 'Laiške nerasta atkūrimo nuoroda')
        return match.group(1)

    def test_ta30_skirtingos_slaptazodziu_maisos_ir_ilgio_riba(self):
        for u in (self.a, self.b):
            self.assertNotEqual(u.password, PASSWORD)
            self.assertTrue(u.check_password(PASSWORD))
        self.assertNotEqual(self.a.password, self.b.password)
        with self.assertRaises(ValidationError):
            validate_password('Xq7!zR9', self.a)
        validate_password('Xq7!zR9k', self.a)

    def test_ta30_nepatvirtinta_ir_deaktyvuota_sesija(self):
        for busena in (Naudotojas.Busena.NEPATVIRTINTA, Naudotojas.Busena.DEAKTYVUOTA):
            with self.subTest(busena=busena):
                # Atskiri, neprieštaringi pradiniai duomenys kiekvienai būsenai.
                u = Naudotojas.objects.create_user(
                    f'ta30-{busena.value}@example.test', PASSWORD,
                    vardas='Testas', pavarde='TA30', role=Naudotojas.Role.KLIENTAS,
                    paskyros_busena=busena,
                    patvirtinta_at=None if busena == Naudotojas.Busena.NEPATVIRTINTA else timezone.now())
                self.client.logout()
                self.login(u)
                # DR3: tik aktyvi ir patvirtinta paskyra gali prisijungti.
                self.assertNotIn('_auth_user_id', self.client.session,
                                 f'DR3: sukurta sesija paskyrai {busena.value}')
                self.assertNotEqual(self.client.get(reverse('paskyros:profilis')).status_code, 200)

    def test_ta30_blokavimo_15_min_riba(self):
        self.a.blokuota_iki = timezone.now() + timedelta(minutes=15)
        self.a.save(update_fields=['blokuota_iki'])
        self.login(self.a)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.a.blokuota_iki = timezone.now() - timedelta(seconds=1)
        self.a.save(update_fields=['blokuota_iki'])
        self.login(self.a)
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(settings.BLOKAVIMO_TRUKME_MIN, 15)

    def test_ta30_mfa_kodas_nepanaudojamas_antra_karta(self):
        self.login(self.admin)
        match = re.search(r'\b(\d{6})\b', mail.outbox[-1].body)
        self.assertIsNotNone(match)
        kodas = match.group(1)
        url = reverse('paskyros:admin_kodas')
        self.client.post(url, {'kodas': kodas})
        self.assertIn('_auth_user_id', self.client.session)
        self.client.post(reverse('paskyros:atsijungimas'))
        self.client.post(url, {'kodas': kodas})
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_ta31_atkurimo_galiojimo_riba_ir_silpnas_slaptazodis(self):
        url = self.reset_url(self.a)
        sena = self.a.password
        self.client.post(url, {'slaptazodis1':'abc','slaptazodis2':'abc'})
        self.a.refresh_from_db()
        self.assertEqual(self.a.password, sena)
        PaskyrosZetonas.objects.filter(naudotojas=self.a).update(galioja_iki=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.client.get(url).status_code, 400)
        self.a.refresh_from_db()
        self.assertEqual(self.a.password, sena)
        self.assertEqual(settings.ATKURIMO_NUORODOS_GALIOJIMAS_MIN, 60)

    def test_ta31_deaktyvuotai_paskyrai_atkurimas_neleidziamas(self):
        url = self.reset_url(self.a)
        self.a.paskyros_busena = Naudotojas.Busena.DEAKTYVUOTA
        self.a.save(update_fields=['paskyros_busena'])
        sena = self.a.password
        self.client.post(url, {'slaptazodis1':'Naujas!987654','slaptazodis2':'Naujas!987654'})
        self.a.refresh_from_db()
        with self.subTest(tikrinimas='anksčiau išduoto žetono atmetimas'):
            self.assertEqual(self.a.password, sena,
                             'DR35: deaktyvuotai paskyrai negalima pakeisti slaptažodžio')
        with self.subTest(tikrinimas='naujas atkūrimo prašymas'):
            kiek = len(mail.outbox)
            self.client.post(reverse('paskyros:slaptazodzio_priminimas'), {'el_pastas':self.a.el_pastas})
            self.assertEqual(len(mail.outbox), kiek, 'DR4: deaktyvuotai paskyrai išduota nauja nuoroda')

    def test_ta32_visu_roliu_atsijungimas_ir_seno_slapuko_atmetimas(self):
        for u in (self.a, self.treneris, self.admin):
            with self.subTest(role=u.role):
                self.client.force_login(u)
                key = self.client.cookies[settings.SESSION_COOKIE_NAME].value
                self.client.post(reverse('paskyros:atsijungimas'))
                senas = Client()
                senas.cookies[settings.SESSION_COOKIE_NAME] = key
                self.assertEqual(senas.get(reverse('paskyros:profilis')).status_code, 302)
                self.assertFalse(Session.objects.filter(session_key=key).exists())

    def test_ta32_atkurimas_nutraukia_ankstesne_sesija(self):
        senas = Client()
        senas.force_login(self.a)
        url = self.reset_url(self.a)
        self.client.post(url, {'slaptazodis1':'Naujas!987654','slaptazodis2':'Naujas!987654'})
        self.a.refresh_from_db()
        self.assertTrue(self.a.check_password('Naujas!987654'))
        self.assertEqual(senas.get(reverse('paskyros:profilis')).status_code, 302)

    def test_ta32_neveiklumo_riba(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 1800)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        for minutes, expected in ((29,200),(30,302)):
            with self.subTest(minutes=minutes):
                c = Client(); c.force_login(self.a)
                key = c.cookies[settings.SESSION_COOKIE_NAME].value
                Session.objects.filter(session_key=key).update(expire_date=timezone.now()+timedelta(minutes=30-minutes))
                self.assertEqual(c.get(reverse('paskyros:profilis')).status_code, expected)

    def test_ta34_administratoriaus_kliento_kurimas_ir_dublikatas(self):
        self.client.force_login(self.admin)
        url = reverse('paskyros:naudotojo_kurimas')
        data = self.admin_form(self.a, el_pastas='naujas@example.test', slaptazodis1=PASSWORD, slaptazodis2=PASSWORD)
        self.client.post(url, data)
        u = Naudotojas.objects.get(el_pastas=data['el_pastas'])
        self.assertEqual(u.role, Naudotojas.Role.KLIENTAS)
        self.assertTrue(VeiksmuZurnalas.objects.filter(vykdytojas=self.admin, objekto_id=u.pk, objekto_tipas='naudotojas').exists())
        self.client.post(url, data)
        self.assertEqual(Naudotojas.objects.filter(el_pastas=data['el_pastas']).count(), 1)

    def test_ta34_deaktyvavimas_uzblokuoja_veiksmus_ir_islaiko_istorija(self):
        c = Client(); c.force_login(self.a)
        buvusi = Rezervacija.objects.create(klientas=self.a, treniruote=self.treniruote('Buvusi', dienos=-1))
        busima = Rezervacija.objects.create(klientas=self.a, treniruote=self.t)
        n = Naryste.objects.get(klientas=self.a)
        self.client.force_login(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('paskyros:naudotojo_redagavimas', args=[self.a.pk]), self.admin_form(self.a, paskyros_busena=Naudotojas.Busena.DEAKTYVUOTA))
        self.a.refresh_from_db(); n.refresh_from_db(); buvusi.refresh_from_db(); busima.refresh_from_db()
        self.assertEqual(self.a.paskyros_busena, Naudotojas.Busena.DEAKTYVUOTA)
        self.assertEqual(c.get(reverse('paskyros:profilis')).status_code, 302)
        c.post(self.rezervavimo_url(self.treniruote('Kita', dienos=5)))
        c.post(reverse('narystes:plano_isigijimas', args=[self.planas.pk]), {'kaina':'39.00','trukme_dienomis':'30'})
        self.assertEqual(Rezervacija.objects.filter(klientas=self.a).count(), 2)
        self.assertFalse(Mokejimas.objects.filter(naryste__klientas=self.a).exists())
        self.assertEqual(n.busena, Naryste.Busena.AKTYVI)
        self.assertEqual(buvusi.busena, Rezervacija.Busena.AKTYVI)
        with self.subTest(PF8='būsimos rezervacijos atšaukimas'):
            self.assertEqual(busima.busena, Rezervacija.Busena.ATSAUKTA)
        with self.subTest(PF8='laiškas'):
            self.assertTrue(any(self.a.el_pastas in m.to for m in mail.outbox))

    def test_ta35_trenerio_deaktyvavimas_su_busima_treniruote(self):
        self.client.force_login(self.admin)
        url = reverse('paskyros:naudotojo_redagavimas', args=[self.treneris.pk])
        self.client.post(url, self.admin_form(self.treneris, paskyros_busena=Naudotojas.Busena.DEAKTYVUOTA))
        self.treneris.refresh_from_db()
        self.assertEqual(self.treneris.paskyros_busena, Naudotojas.Busena.PATVIRTINTA,
                         'DR45: negalima deaktyvuoti trenerio su būsima neatšaukta treniruote')

    def test_ta35_trenerio_aktyvavimo_nuoroda(self):
        self.client.force_login(self.admin)
        data = self.admin_form(self.treneris, el_pastas='naujas-treneris@example.test', paskyros_busena=Naudotojas.Busena.NEPATVIRTINTA)
        # Pagal DR45 slaptažodį turi nustatyti pats treneris per nuorodą.
        # Slaptažodžių laukai sąmoningai tušti, kiti formos laukai pateikti.
        data.update(slaptazodis1='', slaptazodis2='', gimimo_data='2000-05-01', telefonas='+37060000000')
        with self.captureOnCommitCallbacks(execute=True):
            ats = self.client.post(reverse('paskyros:naudotojo_kurimas'), data)
        u = Naudotojas.objects.filter(el_pastas=data['el_pastas']).first()
        try:
            klaidos = ats.context['forma'].errors.as_text() if ats.context else ''
        except KeyError:
            klaidos = ''
        self.assertIsNotNone(u, f'DR45: treneris turi būti sukuriamas be administratoriaus nustatyto slaptažodžio. HTTP {ats.status_code}; forma: {klaidos}')
        self.assertEqual(u.paskyros_busena, Naudotojas.Busena.NEPATVIRTINTA)
        self.assertTrue(any(u.el_pastas in m.to for m in mail.outbox))

    def test_ta31_paskyros_patvirtinimas_neaktyvuoja_deaktyvuotos_paskyros(self):
        data={'vardas':'Testas','pavarde':'Testas','el_pastas':'nepatvirtinta@example.test',
              'telefonas':'+37060000000','gimimo_data':'2000-05-01',
              'slaptazodis1':PASSWORD,'slaptazodis2':PASSWORD,'sutikimas':'on'}
        self.client.post(reverse('paskyros:registracija'),data)
        u=Naudotojas.objects.get(el_pastas=data['el_pastas'])
        token=PaskyrosZetonas.objects.get(naudotojas=u)
        liko=token.galioja_iki-timezone.now()
        self.assertTrue(timedelta(hours=23,minutes=59)<liko<=timedelta(hours=24))
        match=re.search(r'https?://testserver(/[^\s<>]+)',mail.outbox[-1].body)
        self.assertIsNotNone(match)
        u.paskyros_busena=Naudotojas.Busena.DEAKTYVUOTA; u.save(update_fields=['paskyros_busena'])
        self.client.get(match.group(1)); u.refresh_from_db()
        self.assertEqual(u.paskyros_busena,Naudotojas.Busena.DEAKTYVUOTA)
