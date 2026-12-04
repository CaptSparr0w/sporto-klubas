"""
Sporto klubo valdymo informacinės sistemos nustatymai.

Slapti ir aplinkai būdingi duomenys (DB slaptažodis, SECRET_KEY, pašto nustatymai)
skaitomi iš .env failo, kuris į GitHub nekeliamas (NR18).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "taip", "yes")


SECRET_KEY = env("DJANGO_SECRET_KEY", "tik-kurimui-pakeisti-produkcijoje")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Sistemos programėlės
    "bendra",         # bendri šablonai, pradiniai langai, veiksmų žurnalas
    "paskyros",       # 1 žmogus: naudotojai, prisijungimas, rolės
    "narystes",       # 2 žmogus: narystės planai, narystės, mokėjimai
    "rezervacijos",   # 3 žmogus: rezervacijos
    "tvarkarastis",   # 4 žmogus: treniruotės, trenerių galimi laikai
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "sporto_klubas.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "sporto_klubas.wsgi.application"

# ---------------------------------------------------------------------------
# Duomenų bazė (NR14). Pagal nutylėjimą MySQL; greitam bandymui galima
# nustatyti DB_ENGINE=sqlite.
# ---------------------------------------------------------------------------
if env("DB_ENGINE", "mysql") == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("DB_NAME", "sporto_klubas"),
            "USER": env("DB_USER", "root"),
            "PASSWORD": env("DB_PASSWORD", ""),
            "HOST": env("DB_HOST", "127.0.0.1"),
            "PORT": env("DB_PORT", "3306"),
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
            "TEST": {
                "CHARSET": "utf8mb4",
                "COLLATION": "utf8mb4_unicode_ci",
            },
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Naudotojai ir slaptažodžiai (DR1, DR3, NR29)
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "paskyros.Naudotojas"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Slaptažodžiai saugomi PBKDF2-SHA256 maiša su individualia druska (Django numatytasis).
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

LOGIN_URL = "paskyros:prisijungimas"
LOGIN_REDIRECT_URL = "bendra:pradzia"
LOGOUT_REDIRECT_URL = "paskyros:prisijungimas"

# Paskyros saugumo parametrai
PRISIJUNGIMO_BANDYMU_LIMITAS = 5        # DR3
BLOKAVIMO_TRUKME_MIN = 15               # DR3
PATVIRTINIMO_NUORODOS_GALIOJIMAS_VAL = 24  # DR2
ATKURIMO_NUORODOS_GALIOJIMAS_MIN = 60   # DR4
ADMIN_KODO_GALIOJIMAS_MIN = 10          # NR29
ADMIN_KODO_BANDYMU_LIMITAS = 5

# Sesija baigiasi po 30 min. neveiklumo (NR30)
SESSION_COOKIE_AGE = 30 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True

# ---------------------------------------------------------------------------
# Kalba, laikas ir formatai (NR01, NR02)
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "lt"
TIME_ZONE = "Europe/Vilnius"
USE_I18N = True
USE_TZ = True
FORMAT_MODULE_PATH = ["sporto_klubas.formats"]

# ---------------------------------------------------------------------------
# Statiniai failai
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------------------
# El. paštas. Kuriant laiškai rodomi terminale (console); Mailtrap ar kitam
# SMTP serveriui reikia nustatyti EMAIL_BACKEND ir SMTP parametrus .env faile.
# ---------------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Sporto klubas <noreply@sportoklubas.lt>")

# ---------------------------------------------------------------------------
# Saugumas, kai sistema paleidžiama per HTTPS (NR17)
# ---------------------------------------------------------------------------
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)

# ---------------------------------------------------------------------------
# Žurnalai (NR20): klaidos ir nepavykęs laiškų siuntimas
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "paprastas": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "paprastas"},
    },
    "loggers": {
        "django": {"handlers": ["console"], "level": "WARNING"},
        # Kiekviena užklausa rodoma terminale (GET/POST, atsakymo kodas)
        "django.server": {"handlers": ["console"], "level": "INFO", "propagate": False},
        # Į žurnalą rašomos tik serverio klaidos (500), ne 403/404 (NR20)
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "paskyros": {"handlers": ["console"], "level": "INFO"},
        "bendra": {"handlers": ["console"], "level": "INFO"},
    },
}
