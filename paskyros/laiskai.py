"""
El. laiškų siuntimas. Nepavykus išsiųsti laiško, atlikta operacija neatšaukiama,
o klaida užregistruojama žurnale (NR10, NR20).
"""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

logger = logging.getLogger(__name__)


def _siusti(gavejas, tema, tekstas):
    try:
        issiusta = send_mail(tema, tekstas, settings.DEFAULT_FROM_EMAIL, [gavejas], fail_silently=False)
        if not issiusta:
            logger.warning("Laiškas „%s“ adresu %s neišsiųstas", tema, gavejas)
        return bool(issiusta)
    except Exception:
        logger.exception("Nepavyko išsiųsti laiško „%s“ adresu %s", tema, gavejas)
        return False


def siusti_narystes_priminima(naryste):
    tekstas = (
        f"Sveiki, {naryste.klientas.vardas},\n\n"
        f"Jūsų narystė „{naryste.planas.pavadinimas}“ galioja iki {naryste.galioja_iki:%Y-%m-%d} imtinai. "
        "Narystę galite pratęsti sporto klubo sistemos skiltyje „Mano narystė“."
    )
    return _siusti(naryste.klientas.el_pastas, "Baigiasi sporto klubo narystė", tekstas)


def siusti_patvirtinimo_laiska(request, naudotojas, zetonas):
    nuoroda = request.build_absolute_uri(reverse("paskyros:patvirtinti_el_pasta", args=[zetonas]))
    tekstas = (
        f"Sveiki, {naudotojas.vardas},\n\n"
        "ačiū, kad užsiregistravote sporto klubo sistemoje. Norėdami patvirtinti "
        "el. pašto adresą, atidarykite šią nuorodą:\n\n"
        f"{nuoroda}\n\n"
        f"Nuoroda galioja {settings.PATVIRTINIMO_NUORODOS_GALIOJIMAS_VAL} val.\n"
        "Jei nesiregistravote, šį laišką ignoruokite."
    )
    return _siusti(naudotojas.el_pastas, "Patvirtinkite el. pašto adresą", tekstas)


def siusti_atkurimo_laiska(request, naudotojas, zetonas):
    nuoroda = request.build_absolute_uri(reverse("paskyros:slaptazodzio_atkurimas", args=[zetonas]))
    tekstas = (
        f"Sveiki, {naudotojas.vardas},\n\n"
        "gavome prašymą atkurti jūsų slaptažodį. Naują slaptažodį galite nustatyti čia:\n\n"
        f"{nuoroda}\n\n"
        f"Nuoroda vienkartinė ir galioja {settings.ATKURIMO_NUORODOS_GALIOJIMAS_MIN} min.\n"
        "Jei slaptažodžio atkurti neprašėte, šį laišką ignoruokite."
    )
    return _siusti(naudotojas.el_pastas, "Slaptažodžio atkūrimas", tekstas)


def siusti_admin_koda(naudotojas, kodas):
    tekstas = (
        f"Jūsų prisijungimo kodas: {kodas}\n\n"
        f"Kodas galioja {settings.ADMIN_KODO_GALIOJIMAS_MIN} min. "
        "Jei bandėte prisijungti ne jūs, nedelsdami pakeiskite slaptažodį."
    )
    return _siusti(naudotojas.el_pastas, "Prisijungimo kodas", tekstas)
