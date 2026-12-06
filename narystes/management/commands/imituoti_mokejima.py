from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from narystes.models import Mokejimas
from narystes.mokejimai import MokejimoRezultatoKlaida, apdoroti_mokejimo_rezultata


class Command(BaseCommand):
    help = "Vietinėje SQLite kūrimo aplinkoje imituoja galutinį mokėjimo rezultatą."

    def add_arguments(self, parser):
        parser.add_argument("mokejimo_id", type=int)
        parser.add_argument("busena", choices=[Mokejimas.Busena.SEKMINGAS, Mokejimas.Busena.NESEKMINGAS])

    def handle(self, *args, **options):
        if not settings.DEBUG or settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("Komanda skirta SQLite kūrimo aplinkai su įjungtu DEBUG.")

        mokejimo_id = options["mokejimo_id"]
        try:
            mokejimas = Mokejimas.objects.get(pk=mokejimo_id)
            rezultatas = apdoroti_mokejimo_rezultata(
                mokejimo_id, f"imitacija-{mokejimo_id}", mokejimas.suma, mokejimas.valiuta, options["busena"],
            )
        except Mokejimas.DoesNotExist as klaida:
            raise CommandError("Mokėjimas nerastas.") from klaida
        except MokejimoRezultatoKlaida as klaida:
            raise CommandError(str(klaida)) from klaida
        except IntegrityError as klaida:
            raise CommandError("Mokėjimo operacijos nepavyko išsaugoti.") from klaida

        self.stdout.write(self.style.SUCCESS(f"Mokėjimas #{rezultatas.pk}: {rezultatas.get_busena_display()}"))
