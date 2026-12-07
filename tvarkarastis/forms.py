from django import forms
from django.core.exceptions import ValidationError

from paskyros.models import Naudotojas
from rezervacijos.forms import TvarkarascioFiltrai
from .models import LaikoPasiulymas, TrenerioGalimasLaikas


def datos_laukas(label):
    # Native datetime-local/time controls may show AM/PM regardless of the
    # Django format. Keep the date picker, but render time explicitly as HH:MM.
    return forms.SplitDateTimeField(
        label=label,
        input_date_formats=["%Y-%m-%d"],
        input_time_formats=["%H:%M"],
        help_text="Laikas 24 val. formatu (HH:MM), pvz., 09:00 arba 18:30. Lietuvos laikas.",
        widget=forms.SplitDateTimeWidget(
            date_format="%Y-%m-%d", time_format="%H:%M",
            date_attrs={"type": "date", "aria-label": f"{label}: data"},
            time_attrs={
                "type": "text", "placeholder": "HH:MM", "maxlength": "5",
                "pattern": "([01][0-9]|2[0-3]):[0-5][0-9]",
                "aria-label": f"{label}: laikas (24 val.)",
            },
        ),
    )


class LaikoForma(forms.ModelForm):
    pradzia = datos_laukas("Pradžia")
    pabaiga = datos_laukas("Pabaiga")

    class Meta:
        model = TrenerioGalimasLaikas
        fields = ["pradzia", "pabaiga"]

    def clean(self):
        d = super().clean()
        if d.get("pradzia") and d.get("pabaiga") and d["pabaiga"] <= d["pradzia"]:
            raise ValidationError("Intervalo pabaiga turi būti vėlesnė už pradžią.")
        return d


class TreniruotesForma(forms.ModelForm):
    pradzia = datos_laukas("Pradžia")
    versija = forms.IntegerField(widget=forms.HiddenInput, min_value=0, initial=0)

    class Meta:
        model = LaikoPasiulymas
        fields = ["pavadinimas", "treneris", "sale", "pradzia", "trukme_min", "vietu_limitas"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["treneris"].queryset = Naudotojas.objects.filter(
            role=Naudotojas.Role.TRENERIS, paskyros_busena=Naudotojas.Busena.PATVIRTINTA,
        )
        for field in ("trukme_min", "vietu_limitas"):
            self.fields[field].min_value = 1
            self.fields[field].widget.attrs["min"] = 1


class AtsakymoForma(forms.Form):
    versija = forms.IntegerField(widget=forms.HiddenInput, min_value=1)
    sprendimas = forms.ChoiceField(label="Atsakymas", choices=[
        ("patvirtinti", "Patvirtinti"), ("atmesti", "Atmesti"),
    ])
    atsakymas = forms.CharField(label="Komentaras", required=False, max_length=1000,
                               widget=forms.Textarea(attrs={"rows": 3}))


class VeiksmoForma(forms.Form):
    versija = forms.IntegerField(widget=forms.HiddenInput, min_value=0)
    patvirtinu = forms.BooleanField(label="Patvirtinu veiksmą")


class TvarkarascioForma(TvarkarascioFiltrai):
    busena = forms.ChoiceField(label="Būsena", required=False,
                              choices=[("", "Visos būsenos"), ("juodrastis", "Juodraštis")] + list(LaikoPasiulymas.Busena.choices))
