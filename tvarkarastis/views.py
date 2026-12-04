"""
4 žmogus: DR13–DR15, DR23–DR24: treniruočių kūrimas, trenerių užimtumas, dalyvių sąrašai.

Laikinas pradinis langas – pakeiskite jį savo funkcionalumu.
Prieigos teisėms naudokite paskyros.decorators.role_required.
"""
from bendra.views import kuriama


def index(request):
    return kuriama(request, pavadinimas="Treniruočių tvarkaraščio valdymas", atsakingas="4 žmogus")
