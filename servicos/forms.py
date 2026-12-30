from django import forms

from .models import PrecoServico


class PrecoServicoForm(forms.ModelForm):
    class Meta:
        model = PrecoServico
        fields = ("preco",)
        labels = {"preco": "Valor (R$)"}
        widgets = {
            "preco": forms.NumberInput(
                attrs={"class": "form-control", "min": "0", "step": "0.01", "inputmode": "decimal"}
            )
        }
