import re
from datetime import date, time

from django import forms
from django.conf import settings
from django.utils import timezone

from servicos.models import PrecoServico, Servico, TipoVeiculo
from .availability import available_slots


def normalize_phone(value):
    digits = re.sub(r"\D", "", value)
    if len(digits) in (10, 11):
        digits = "55" + digits
    if not 8 <= len(digits) <= 15 or digits.startswith("0"):
        raise forms.ValidationError("Informe um telefone válido com DDD.")
    return f"+{digits}"


class BookingForm(forms.Form):
    nome = forms.CharField(
        max_length=120,
        label="Seu nome",
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "name"}),
    )
    telefone = forms.CharField(
        max_length=24,
        label="WhatsApp",
        help_text="Inclua o DDD.",
        widget=forms.TextInput(attrs={"class": "form-control", "type": "tel", "autocomplete": "tel"}),
    )
    servico = forms.ModelChoiceField(
        queryset=Servico.objects.none(),
        label="Serviço",
        empty_label="Selecione um serviço",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    tipo_veiculo = forms.ChoiceField(
        choices=[("", "Selecione o tipo de veículo")] + list(TipoVeiculo.choices),
        label="Tipo de veículo",
        widget=forms.Select(attrs={"class": "form-select", "id": "id_tipo_veiculo"}),
    )
    modelo_veiculo = forms.CharField(
        max_length=120,
        label="Modelo do veículo",
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ex.: Honda CG 160 ou Onix"}),
    )
    placa = forms.CharField(
        max_length=8,
        label="Placa",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "ABC1D23"}),
    )
    data = forms.DateField(
        label="Data",
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    horario = forms.ChoiceField(
        label="Horário",
        choices=(),
        widget=forms.Select(attrs={"class": "form-select", "data-slots": "true"}),
    )
    forma_pagamento = forms.ChoiceField(
        label="Forma de pagamento",
        choices=(),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["servico"].queryset = Servico.objects.filter(
            disponivel=True,
            precos_veiculo__ativo=True,
            precos_veiculo__preco__gt=0,
        ).distinct().order_by("nome")
        payment_methods = settings.PAYMENT_METHODS
        self.fields["forma_pagamento"].choices = [("", "Selecione uma opção")] + [
            (method, method) for method in payment_methods
        ]
        self.fields["forma_pagamento"].required = bool(payment_methods)
        self.fields["data"].widget.attrs["min"] = timezone.localdate().isoformat()
        data = self.data if self.is_bound else self.initial
        selected_vehicle = data.get("tipo_veiculo")
        if selected_vehicle == TipoVeiculo.MOTO:
            self.fields["modelo_veiculo"].label = "Modelo da moto"
            self.fields["modelo_veiculo"].required = True
            self.fields["servico"].queryset = Servico.objects.filter(
                disponivel=True,
                precos_veiculo__tipo_veiculo=TipoVeiculo.MOTO,
                precos_veiculo__ativo=True,
                precos_veiculo__preco__gt=0,
            ).distinct().order_by("nome")
        elif selected_vehicle:
            self.fields["servico"].queryset = Servico.objects.filter(
                disponivel=True,
                precos_veiculo__tipo_veiculo=selected_vehicle,
                precos_veiculo__ativo=True,
                precos_veiculo__preco__gt=0,
            ).distinct().order_by("nome")
        try:
            service = Servico.objects.get(pk=data.get("servico"), disponivel=True)
            day = date.fromisoformat(data.get("data", ""))
            self.fields["horario"].choices = [
                (slot.strftime("%H:%M"), slot.strftime("%H:%M"))
                for slot in available_slots(day, service, selected_vehicle)
            ]
        except (Servico.DoesNotExist, TypeError, ValueError):
            pass

    def clean_telefone(self):
        return normalize_phone(self.cleaned_data["telefone"])

    def clean_data(self):
        day = self.cleaned_data["data"]
        if day < timezone.localdate():
            raise forms.ValidationError("Escolha hoje ou uma data futura.")
        return day

    def clean_placa(self):
        placa = re.sub(r"[^A-Za-z0-9]", "", self.cleaned_data["placa"]).upper()
        if not re.fullmatch(r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}", placa):
            raise forms.ValidationError("Informe uma placa válida no padrão antigo (ABC1234) ou Mercosul (ABC1D23).")
        return placa

    def clean(self):
        cleaned = super().clean()
        service = cleaned.get("servico")
        vehicle_type = cleaned.get("tipo_veiculo")
        if service and vehicle_type:
            vehicle_price = PrecoServico.objects.filter(
                servico=service,
                tipo_veiculo=vehicle_type,
                ativo=True,
                preco__gt=0,
            ).first()
            if not vehicle_price or not vehicle_price.ativo or vehicle_price.preco <= 0:
                self.add_error("tipo_veiculo", "O preço deste veículo ainda não foi configurado. Fale com a equipe.")
            else:
                cleaned["preco_calculado"] = vehicle_price.preco
                cleaned["duracao_calculada"] = vehicle_price.duracao_minutos
        day = cleaned.get("data")
        selected_time = cleaned.get("horario")
        if service and day and selected_time:
            actual_times = {slot.strftime("%H:%M") for slot in available_slots(day, service, vehicle_type)}
            if selected_time not in actual_times:
                self.add_error("horario", "Este horário acabou de ficar indisponível. Escolha outro.")
        return cleaned
