from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from paskyros.models import Naudotojas

from .models import Mokejimas, Naryste


class MokejimoRezultatoKlaida(ValueError):
    pass


@transaction.atomic
def apdoroti_mokejimo_rezultata(mokejimo_id, operacijos_id, suma, valiuta, busena):
    """Išsaugo jau autentifikuoto mokėjimo šaltinio galutinį rezultatą."""
    if busena not in (Mokejimas.Busena.SEKMINGAS, Mokejimas.Busena.NESEKMINGAS):
        raise MokejimoRezultatoKlaida("Reikalinga galutinė mokėjimo būsena.")
    if not operacijos_id or len(operacijos_id) > 150:
        raise MokejimoRezultatoKlaida("Netinkamas mokėjimo operacijos ID.")

    irasas = Mokejimas.objects.select_related("naryste").get(pk=mokejimo_id)
    Naudotojas.objects.select_for_update().get(pk=irasas.naryste.klientas_id)
    naryste = Naryste.objects.select_for_update().get(pk=irasas.naryste_id)
    mokejimas = Mokejimas.objects.select_for_update().get(pk=mokejimo_id)
    if mokejimas.suma != suma or mokejimas.valiuta != valiuta:
        raise MokejimoRezultatoKlaida("Mokėjimo suma arba valiuta nesutampa su užsakymu.")
    if mokejimas.teikejo_operacijos_id and mokejimas.teikejo_operacijos_id != operacijos_id:
        raise MokejimoRezultatoKlaida("Mokėjimas susietas su kita operacija.")
    if mokejimas.busena == busena and mokejimas.teikejo_operacijos_id == operacijos_id:
        return mokejimas
    if mokejimas.busena != Mokejimas.Busena.INICIJUOTAS:
        raise MokejimoRezultatoKlaida("Šio mokėjimo rezultatas jau užregistruotas.")
    isigijimas = mokejimas.paskirtis == Mokejimas.Paskirtis.ISIGIJIMAS
    if isigijimas != (naryste.busena == Naryste.Busena.LAUKIAMA_MOKEJIMO):
        raise MokejimoRezultatoKlaida("Užsakymas jau apdorotas.")

    dabar = timezone.now()
    mokejimas.busena = busena
    mokejimas.teikejo_operacijos_id = operacijos_id
    mokejimas.patvirtinta_at = dabar
    mokejimas.save(update_fields=["busena", "teikejo_operacijos_id", "patvirtinta_at"])
    if busena == Mokejimas.Busena.SEKMINGAS:
        mokejimo_data = timezone.localdate(dabar)
        pratesimo_pradzia = mokejimo_data
        if not isigijimas and naryste.galioja_iki and naryste.galioja_iki >= mokejimo_data:
            pratesimo_pradzia = naryste.galioja_iki
        else:
            naryste.galioja_nuo = mokejimo_data
        naryste.busena = Naryste.Busena.AKTYVI
        naryste.planas_id = mokejimas.pasirinktas_planas_id
        naryste.galioja_iki = pratesimo_pradzia + timedelta(days=mokejimas.trukme_dienomis_pirkimo_metu)
        naryste.priminimas_issiustas_at = None
        naryste.save(update_fields=["busena", "planas", "galioja_nuo", "galioja_iki", "priminimas_issiustas_at"])
    return mokejimas
