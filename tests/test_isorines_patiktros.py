"""Išorinių / rankinių patikrų registras. SKIP nėra PASS.
Tai nėra automatizuotos rankinių veiksmų imitacijos. Žr. RANKINES_PATIKROS.md.
"""
from unittest import TestCase

class IsorinesPatikros(TestCase):
    def test_ta62_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-62 – Sąsajos ir naršyklių patikra; žr. RANKINES_PATIKROS.md')

    def test_ta63_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-63 – Švarus ir saugus diegimas; žr. RANKINES_PATIKROS.md')

    def test_ta64_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-64 – Dviejų klubų dieginiai; žr. RANKINES_PATIKROS.md')

    def test_ta65_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-65 – Peržiūrų ir rezervacijų apkrova; žr. RANKINES_PATIKROS.md')

    def test_ta68_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-68 – Kopija ir atkūrimas po nesėkmingo diegimo; žr. RANKINES_PATIKROS.md')

    def test_ta69_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-69 – Stebėsena ir priežiūros dokumentai; žr. RANKINES_PATIKROS.md')

    def test_ta70_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-70 – Mėnesio pasiekiamumas; žr. RANKINES_PATIKROS.md')

    def test_ta71_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-71 – Privatumas ir duomenų subjektų teisės; žr. RANKINES_PATIKROS.md')

    def test_ta72_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-72 – Pirkimo sąlygos ir slapukai; žr. RANKINES_PATIKROS.md')

    def test_ta73_reikia_isoriniu_irodymu(self):
        self.skipTest('MANUAL: TA-73 – Incidentų valdymas ir licencijos; žr. RANKINES_PATIKROS.md')

