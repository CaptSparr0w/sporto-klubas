"""
2 žmogus: DR6–DR12: narystės planai, įsigijimas, pratęsimas, mokėjimai.

Laikinas pradinis langas – pakeiskite jį savo funkcionalumu.
Prieigos teisėms naudokite paskyros.decorators.role_required.
"""
from bendra.views import kuriama


def index(request):
    return kuriama(request, pavadinimas="Narystės", atsakingas="2 žmogus")
