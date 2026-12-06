from django import forms
from paskyros.models import Naudotojas
from django.utils import timezone
from tvarkarastis.models import Treniruote


class TrenerioPasirinkimas(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.vardas_pavarde


class TvarkarascioFiltrai(forms.Form):
    nuo = forms.DateField(
        label="Data nuo",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
    iki = forms.DateField(
        label="Data iki",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
    pavadinimas = forms.CharField(
        label="Treniruotės pavadinimas",
        required=False,
        max_length=150
    )
    treneris = TrenerioPasirinkimas(
        label="Treneris",
        queryset=Naudotojas.objects.filter(role=Naudotojas.Role.TRENERIS),
        required=False,
        empty_label="Visi treneriai"
    )

    def clean(self):
        duomenys = super().clean()
        nuo = duomenys.get("nuo")
        iki = duomenys.get("iki")

        if nuo and iki and nuo > iki:
            self.add_error("iki", "Pabaigos data negali būti ankstesnė už pradžios datą.")

        return duomenys

class AdminRezervacijosForma(forms.Form):
    klientas = forms.ModelChoiceField(
        label="Klientas",
        queryset=Naudotojas.objects.filter(
            role=Naudotojas.Role.KLIENTAS
        )
    )
    treniruote = forms.ModelChoiceField(
        label="Treniruotė",
        queryset=Treniruote.objects.none()
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["treniruote"].queryset = Treniruote.objects.filter(
            busena=Treniruote.Busena.PASKELBTA,
            pradzia__gt=timezone.now()
        )

class PerkelimoForma(forms.Form):
    treniruote = forms.ModelChoiceField(
        label="Nauja treniruotė",
        queryset=Treniruote.objects.none()
    )

    def __init__(self, *args, treniruote_id, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["treniruote"].queryset = Treniruote.objects.filter(
            busena=Treniruote.Busena.PASKELBTA,
            pradzia__gt=timezone.now()
        ).exclude(pk=treniruote_id)