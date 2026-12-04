"""
Pagalbinė funkcija veiksmų registravimui (PF6, NR30). Naudoja visi komandos nariai:

    from bendra.zurnalas import registruoti_veiksma
    from bendra.models import VeiksmuZurnalas

    registruoti_veiksma(request.user, VeiksmuZurnalas.Veiksmas.SUKURTA, treniruote)
"""
from .models import VeiksmuZurnalas


def registruoti_veiksma(vykdytojas, veiksmas, objektas):
    return VeiksmuZurnalas.objects.create(
        vykdytojas=vykdytojas,
        veiksmas=veiksmas,
        objekto_tipas=objektas._meta.model_name,
        objekto_id=objektas.pk,
    )
