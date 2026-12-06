from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from narystes.galiojimas import tikrinti_narystes


class Command(BaseCommand):
    help = "Pažymi pasibaigusias narystes ir išsiunčia priminimus likus 7 dienoms."

    def handle(self, *args, **options):
        pasibaigusios, issiusta, nepavyko = tikrinti_narystes(timezone.localdate())
        self.stdout.write(f"Pasibaigusios narystės: {pasibaigusios}. Išsiųsti priminimai: {issiusta}.")
        if nepavyko:
            raise CommandError(f"Nepavyko išsiųsti priminimų: {nepavyko}. Tą pačią dieną galima bandyti dar kartą.")
