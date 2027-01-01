from django import forms

from .models import PrecoServico, Servico


class ServicoForm(forms.ModelForm):
    class Meta:
        model = Servico
        fields = ("nome", "descricao", "preco", "duracao_minutos", "disponivel")
        labels = {
            "nome": "Nome do serviço",
            "descricao": "Descrição",
            "preco": "Preço base (R$)",
            "duracao_minutos": "Duração padrão (min)",
            "disponivel": "Serviço disponível",
        }
        widgets = {
            "nome": forms.TextInput(attrs={"class": "form-control"}),
            "descricao": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "preco": forms.NumberInput(
                attrs={"class": "form-control", "min": "0", "step": "0.01", "inputmode": "decimal"}
            ),
            "duracao_minutos": forms.NumberInput(
                attrs={"class": "form-control", "min": "1", "step": "5", "inputmode": "numeric"}
            ),
            "disponivel": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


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
