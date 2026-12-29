import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError


class FuncionarioCreationForm(UserCreationForm):
    first_name = forms.CharField(label="Nome", max_length=150)
    last_name = forms.CharField(label="Sobrenome", max_length=150, required=False)
    email = forms.EmailField(label="Email", required=False)
    telefone = forms.CharField(label="Telefone", max_length=20, required=False)
    cargo = forms.CharField(label="Função", max_length=80, initial="Atendente")

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "first_name", "last_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Usuário de acesso"
        self.fields["password1"].label = "Senha"
        self.fields["password2"].label = "Confirme a senha"
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class NumeroWhatsAppPublicoForm(forms.Form):
    numero = forms.CharField(
        label="Número comercial do WhatsApp",
        max_length=32,
        required=False,
        help_text="Use o código do país. No Brasil, um número com DDD recebe o prefixo 55 automaticamente.",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "type": "tel",
                "autocomplete": "tel",
                "placeholder": "+55 (11) 99999-9999",
            }
        ),
    )

    def clean_numero(self):
        digits = re.sub(r"\D", "", self.cleaned_data["numero"])
        if not digits:
            return ""
        if len(digits) in (10, 11):
            digits = "55" + digits
        if not 12 <= len(digits) <= 15:
            raise ValidationError("Informe o número com DDD e código do país.")
        return digits


class TeamMemberAccountForm(UserCreationForm):
    first_name = forms.CharField(label="Nome", max_length=150)

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "first_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Usuário"
        self.fields["password1"].label = "Senha"
        self.fields["password2"].label = "Confirmar senha"
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
