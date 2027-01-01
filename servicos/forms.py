from django import forms

from .models import PrecoServico


class PrecoServicoForm(forms.ModelForm):
    class Meta:
        model = PrecoServico
        fields = ("preco", "duracao_minutos", "ativo")
        labels = {
            "preco": "Valor (R$)",
            "duracao_minutos": "Duração (min)",
            "ativo": "Ativo",
        }
        widgets = {
            "preco": forms.NumberInput(
                attrs={"class": "form-control", "min": "0", "step": "0.01", "inputmode": "decimal"}
            ),
            "duracao_minutos": forms.NumberInput(
                attrs={"class": "form-control", "min": "1", "step": "5", "inputmode": "numeric"}
            ),
        }
