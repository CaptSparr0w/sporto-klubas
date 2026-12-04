"""
Slaptažodžio taisyklės su pranešimais lietuvių kalba (DR1, NR01, NR29).
Naudojamos settings.py nustatyme AUTH_PASSWORD_VALIDATORS.
"""
from django.core.exceptions import ValidationError


class MinimalusIlgisValidator:
    def __init__(self, min_length=8):
        self.min_length = min_length

    def validate(self, password, user=None):
        if len(password) < self.min_length:
            raise ValidationError(
                f"Slaptažodis per trumpas – jį turi sudaryti bent {self.min_length} simbolių.",
                code="password_too_short",
            )

    def get_help_text(self):
        return f"Slaptažodį turi sudaryti bent {self.min_length} simbolių."


class NeVienSkaiciaiValidator:
    def validate(self, password, user=None):
        if password.isdigit():
            raise ValidationError(
                "Slaptažodis negali būti sudarytas vien iš skaičių.",
                code="password_entirely_numeric",
            )

    def get_help_text(self):
        return "Slaptažodis negali būti sudarytas vien iš skaičių."
