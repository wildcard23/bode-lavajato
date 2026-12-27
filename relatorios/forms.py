from django import forms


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
