"""ISPK reikalavimais grindžiami testai. TA numeriai iš bendro Word plano.
Faktinė būsena nustatoma tik paleidus testus projekto testavimo aplinkoje.
"""
from datetime import timedelta
from decimal import Decimal
from django.urls import reverse
from django.utils import timezone
from narystes.models import Naryste, NarystesPlanas
from paskyros.models import Naudotojas
from rezervacijos.models import Rezervacija
from tvarkarastis.models import Treniruote


class Duomenys:
    def paruosti(self):
        self.dabar = timezone.now()
        self.siandien = timezone.localdate(self.dabar)
        self.a = self.naudotojas('a')
        self.b = self.naudotojas('b')
        self.treneris = self.naudotojas('treneris', Naudotojas.Role.TRENERIS)
        self.admin = self.naudotojas('admin', Naudotojas.Role.ADMINISTRATORIUS)
        self.planas = NarystesPlanas.objects.create(
            pavadinimas='Testinis planas', trukme_dienomis=30, kaina=Decimal('39.00'))
        self.naryste(self.a)
        self.naryste(self.b)
        self.t = self.treniruote('Joga', limitas=2)

    def naudotojas(self, vardas, role=Naudotojas.Role.KLIENTAS):
        return Naudotojas.objects.create_user(
            f'{vardas}@example.test', 'Testinis!123456', vardas=vardas,
            pavarde='Testas', role=role, paskyros_busena=Naudotojas.Busena.PATVIRTINTA,
            patvirtinta_at=timezone.now())

    def naryste(self, klientas):
        return Naryste.objects.create(klientas=klientas, planas=self.planas,
            busena=Naryste.Busena.AKTYVI, galioja_nuo=self.siandien,
            galioja_iki=self.siandien + timedelta(days=30))

    def treniruote(self, pavadinimas, limitas=5, dienos=3,
                   busena=Treniruote.Busena.PASKELBTA):
        return Treniruote.objects.create(treneris=self.treneris, pavadinimas=pavadinimas,
            sale=Treniruote.Sale.DIDZIOJI, pradzia=self.dabar + timedelta(days=dienos),
            trukme_min=60, vietu_limitas=limitas, busena=busena)

    def aktyvios(self, treniruote=None):
        return Rezervacija.objects.filter(treniruote=treniruote or self.t,
                                          busena=Rezervacija.Busena.AKTYVI)

    def rezervavimo_url(self, treniruote=None):
        return reverse('rezervacijos:rezervuoti', args=[(treniruote or self.t).pk])

    def atsaukimo_url(self, rezervacija):
        return reverse('rezervacijos:atsaukti', args=[rezervacija.pk])

    def prisijungti(self, naudotojas):
        # Sąmoningai apeinama autentifikavimo forma: tikrinamos veiksmų teisės,
        # o ne prisijungimo/MFA procedūra.
        self.client.force_login(naudotojas)
