from django import forms

from .models import NarystesPlanas


class NarystesPlanoForma(forms.ModelForm):
    trukme_dienomis = forms.IntegerField(label="Trukmė (d.)", min_value=1)

    class Meta:
        model = NarystesPlanas
        fields = ("pavadinimas", "aprasymas", "trukme_dienomis", "kaina")
        widgets = {"aprasymas": forms.Textarea(attrs={"rows": 4})}

    def clean_kaina(self):
        kaina = self.cleaned_data["kaina"]
        if kaina < 0:
            raise forms.ValidationError("Kaina turi būti ne mažesnė nei 0 EUR.")
        return kaina
