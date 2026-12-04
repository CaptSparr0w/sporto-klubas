import re

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Naudotojas

# NR02: data įvedama ir rodoma formatu MMMM-MM-DD, nepriklausomai nuo naršyklės kalbos
DATOS_LAUKAS = forms.DateInput(
    attrs={"placeholder": "MMMM-MM-DD", "inputmode": "numeric", "maxlength": 10, "autocomplete": "bday"},
    format="%Y-%m-%d",
)


TELEFONO_FORMATAS = re.compile(r"^\+?[0-9]{8,15}$")


class TelefonoMixin:
    """Telefono numerio patikra: tik skaitmenys, nebūtinas + pradžioje, 8–15 skaitmenų."""

    def clean_telefonas(self):
        telefonas = self.cleaned_data.get("telefonas", "").replace(" ", "")
        if telefonas and not TELEFONO_FORMATAS.match(telefonas):
            raise ValidationError("Įveskite telefono numerį skaitmenimis, pvz., +37060000000.")
        return telefonas


class SlaptazodzioLaukaiMixin:
    """Du slaptažodžio laukai su sutapimo ir saugumo patikra (DR1, DR4)."""

    def patikrinti_slaptazodzius(self, naudotojas):
        p1 = self.cleaned_data.get("slaptazodis1")
        p2 = self.cleaned_data.get("slaptazodis2")
        if p1 and p2 and p1 != p2:
            self.add_error("slaptazodis2", "Slaptažodžiai nesutampa.")
            return
        if p1:
            try:
                validate_password(p1, naudotojas)
            except ValidationError as klaida:
                self.add_error("slaptazodis1", klaida)


class RegistracijosForma(TelefonoMixin, SlaptazodzioLaukaiMixin, forms.ModelForm):
    slaptazodis1 = forms.CharField(
        label="Slaptažodis",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Ne trumpesnis nei 8 simboliai, ne vien skaičiai.",
    )
    slaptazodis2 = forms.CharField(
        label="Pakartokite slaptažodį",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    sutikimas = forms.BooleanField(
        label="Sutinku su naudojimosi taisyklėmis ir susipažinau su privatumo pranešimu",
        required=True,
        error_messages={"required": "Registruotis galima tik sutikus su taisyklėmis."},
    )

    class Meta:
        model = Naudotojas
        fields = ["vardas", "pavarde", "el_pastas", "telefonas", "gimimo_data"]
        widgets = {"gimimo_data": DATOS_LAUKAS}

    def clean_el_pastas(self):
        el_pastas = self.cleaned_data["el_pastas"].strip().lower()
        if Naudotojas.objects.filter(el_pastas__iexact=el_pastas).exists():
            raise ValidationError("Šis el. pašto adresas jau užregistruotas. Prisijunkite arba atkurkite slaptažodį.")
        return el_pastas

    def clean_gimimo_data(self):
        data = self.cleaned_data.get("gimimo_data")
        if data and data >= timezone.localdate():
            raise ValidationError("Gimimo data turi būti praeityje.")
        return data

    def clean(self):
        cleaned = super().clean()
        # Slaptažodis tikrinamas su laikinu objektu, kad nebūtų panašus į vardą ar el. paštą
        laikinas = Naudotojas(
            vardas=cleaned.get("vardas", ""),
            pavarde=cleaned.get("pavarde", ""),
            el_pastas=cleaned.get("el_pastas", ""),
        )
        self.patikrinti_slaptazodzius(laikinas)
        return cleaned

    def save(self, commit=True):
        naudotojas = super().save(commit=False)
        naudotojas.set_password(self.cleaned_data["slaptazodis1"])
        naudotojas.role = Naudotojas.Role.KLIENTAS
        naudotojas.paskyros_busena = Naudotojas.Busena.NEPATVIRTINTA
        naudotojas.sutikimas_at = timezone.now()
        if commit:
            naudotojas.save()
        return naudotojas


class PrisijungimoForma(forms.Form):
    el_pastas = forms.EmailField(label="El. paštas", widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}))
    slaptazodis = forms.CharField(label="Slaptažodis", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def clean_el_pastas(self):
        return self.cleaned_data["el_pastas"].strip().lower()


class AdminKodoForma(forms.Form):
    kodas = forms.RegexField(
        label="Prisijungimo kodas",
        regex=r"^\d{6}$",
        error_messages={"invalid": "Kodą sudaro 6 skaitmenys."},
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "autofocus": True}),
    )


class SlaptazodzioPriminimoForma(forms.Form):
    el_pastas = forms.EmailField(label="Registracijos el. paštas")

    def clean_el_pastas(self):
        return self.cleaned_data["el_pastas"].strip().lower()


class NaujoSlaptazodzioForma(SlaptazodzioLaukaiMixin, forms.Form):
    slaptazodis1 = forms.CharField(
        label="Naujas slaptažodis",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Ne trumpesnis nei 8 simboliai, ne vien skaičiai.",
    )
    slaptazodis2 = forms.CharField(
        label="Pakartokite naują slaptažodį",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, naudotojas, *args, **kwargs):
        self.naudotojas = naudotojas
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        self.patikrinti_slaptazodzius(self.naudotojas)
        return cleaned


class ProfilioForma(TelefonoMixin, forms.ModelForm):
    """DR5: klientas gali keisti vardą, pavardę ir telefoną."""

    class Meta:
        model = Naudotojas
        fields = ["vardas", "pavarde", "telefonas"]


class NaudotojoAdministravimoForma(TelefonoMixin, SlaptazodzioLaukaiMixin, forms.ModelForm):
    """DR5 (administratoriaus dalis): naudotojų kūrimas ir redagavimas, rolės priskyrimas."""

    slaptazodis1 = forms.CharField(
        label="Slaptažodis",
        required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    slaptazodis2 = forms.CharField(
        label="Pakartokite slaptažodį",
        required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = Naudotojas
        fields = ["vardas", "pavarde", "el_pastas", "telefonas", "gimimo_data", "role", "paskyros_busena"]
        widgets = {"gimimo_data": DATOS_LAUKAS}

    def __init__(self, *args, redaguoja=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.redaguoja = redaguoja
        if self.instance.pk:
            self.fields["slaptazodis1"].help_text = "Palikite tuščią, jei slaptažodžio keisti nereikia."
        else:
            self.fields["slaptazodis1"].required = True
            self.fields["slaptazodis2"].required = True

    def clean_el_pastas(self):
        el_pastas = self.cleaned_data["el_pastas"].strip().lower()
        kiti = Naudotojas.objects.filter(el_pastas__iexact=el_pastas)
        if self.instance.pk:
            kiti = kiti.exclude(pk=self.instance.pk)
        if kiti.exists():
            raise ValidationError("Šis el. pašto adresas jau užregistruotas.")
        return el_pastas

    def clean(self):
        cleaned = super().clean()
        self.patikrinti_slaptazodzius(self.instance)
        # Administratorius negali pats sau atimti administratoriaus teisių ar deaktyvuoti paskyros
        if self.redaguoja and self.instance.pk == self.redaguoja.pk:
            if cleaned.get("role") != Naudotojas.Role.ADMINISTRATORIUS:
                self.add_error("role", "Negalite pakeisti savo paties rolės.")
            if cleaned.get("paskyros_busena") == Naudotojas.Busena.DEAKTYVUOTA:
                self.add_error("paskyros_busena", "Negalite deaktyvuoti savo paties paskyros.")
        return cleaned

    def save(self, commit=True):
        naudotojas = super().save(commit=False)
        slaptazodis = self.cleaned_data.get("slaptazodis1")
        if slaptazodis:
            naudotojas.set_password(slaptazodis)
            naudotojas.slaptazodis_keistas_at = timezone.now()
        if naudotojas.paskyros_busena == Naudotojas.Busena.PATVIRTINTA and not naudotojas.patvirtinta_at:
            naudotojas.patvirtinta_at = timezone.now()
        if commit:
            naudotojas.save()
        return naudotojas
