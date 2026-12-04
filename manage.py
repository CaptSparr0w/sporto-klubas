#!/usr/bin/env python
"""Django komandų paleidimo failas."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sporto_klubas.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Nepavyko importuoti Django. Ar aktyvuota virtuali aplinka (venv) "
            "ir įdiegti paketai iš requirements.txt?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
