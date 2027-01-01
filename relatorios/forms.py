from django import forms

from .models import ConfiguracaoSite


class ChavePixForm(forms.Form):
    chave_pix = forms.CharField(
        label="Chave Pix",
        max_length=255,
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "autocomplete": "off",
                "placeholder": "Digite sua chave Pix",
            }
        ),
    )


class ConfiguracaoSiteForm(forms.ModelForm):
    class Meta:
        model = ConfiguracaoSite
        fields = ("endereco", "instagram_url", "maps_url")
        labels = {
            "endereco": "Endereço do estabelecimento",
            "instagram_url": "Link do Instagram",
            "maps_url": "Link do Google Maps",
        }
        widgets = {
            "endereco": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Informe o endereço real"}
            ),
            "instagram_url": forms.URLInput(
                attrs={"class": "form-control", "placeholder": "https://www.instagram.com/seu-perfil"}
            ),
            "maps_url": forms.URLInput(
                attrs={"class": "form-control", "placeholder": "https://maps.google.com/..."}
            ),
        }
