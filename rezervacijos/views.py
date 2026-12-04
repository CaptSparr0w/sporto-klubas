"""
3 žmogus: DR16–DR22: tvarkaraščio peržiūra, rezervavimas, atšaukimas.

Laikinas pradinis langas – pakeiskite jį savo funkcionalumu.
Prieigos teisėms naudokite paskyros.decorators.role_required.
"""
from bendra.views import kuriama


def index(request):
    return kuriama(request, pavadinimas="Tvarkaraštis ir rezervacijos", atsakingas="3 žmogus")
