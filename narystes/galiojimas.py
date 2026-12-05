from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from paskyros.laiskai import siusti_narystes_priminima

from .models import Naryste


def galiojancios_narystes(klientas, data):
    """Grąžina narystes, galiojančias nurodytą vietinę kalendorinę dieną."""
    return klientas.narystes.filter(
        busena=Naryste.Busena.AKTYVI, galioja_nuo__lte=data, galioja_iki__gte=data,
    )


def tikrinti_narystes(data):
    aktyvios = Naryste.objects.filter(busena=Naryste.Busena.AKTYVI)
    pasibaigusios = aktyvios.filter(galioja_iki__lt=data).update(busena=Naryste.Busena.PASIBAIGUSI)
    primintinos = aktyvios.filter(
        galioja_nuo__lte=data,
        galioja_iki=data + timedelta(days=7),
        priminimas_issiustas_at__isnull=True,
    )
    issiusta = nepavyko = 0
    for pk in list(primintinos.values_list("pk", flat=True)):
        with transaction.atomic():
            laikas = timezone.now()
            if not primintinos.filter(pk=pk).update(priminimas_issiustas_at=laikas):
                continue
            naryste = Naryste.objects.select_related("klientas", "planas").get(pk=pk)
            if siusti_narystes_priminima(naryste):
                issiusta += 1
            else:
                Naryste.objects.filter(pk=pk).update(priminimas_issiustas_at=None)
                nepavyko += 1
    return pasibaigusios, issiusta, nepavyko
