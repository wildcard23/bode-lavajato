from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import models
from django.core.validators import MinValueValidator

from servicos.models import TipoVeiculo


class HorarioFuncionamento(models.Model):
    DIAS = [
        (0, "Segunda-feira"),
        (1, "Terça-feira"),
        (2, "Quarta-feira"),
        (3, "Quinta-feira"),
        (4, "Sexta-feira"),
        (5, "Sábado"),
        (6, "Domingo"),
    ]
    dia_semana = models.PositiveSmallIntegerField(choices=DIAS, unique=True)
    abre = models.TimeField()
    fecha = models.TimeField()
    aberto = models.BooleanField(default=True)

    class Meta:
        ordering = ["dia_semana"]
        verbose_name = "horário de funcionamento"
        verbose_name_plural = "horários de funcionamento"

    def clean(self):
        if self.abre and self.fecha and self.fecha <= self.abre:
            raise ValidationError({"fecha": "O horário de fechamento deve ser posterior à abertura."})

    def __str__(self):
        return f"{self.get_dia_semana_display()}: {self.abre:%H:%M}–{self.fecha:%H:%M}"


class ConfiguracaoPagamento(models.Model):
    chave_pix = models.CharField(max_length=255, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuração de pagamento"
        verbose_name_plural = "configurações de pagamento"

    def __str__(self):
        return "Configuração de pagamento"


class Agendamento(models.Model):
    class Status(models.TextChoices):
        PENDENTE = "pendente", "Pendente"
        CONFIRMADO = "confirmado", "Confirmado"
        CONCLUIDO = "concluido", "Concluído"
        CANCELADO = "cancelado", "Cancelado"

    cliente = models.ForeignKey("clientes.Cliente", on_delete=models.PROTECT, related_name="agendamentos")
    servico = models.ForeignKey("servicos.Servico", on_delete=models.PROTECT, related_name="agendamentos")
    tipo_veiculo = models.CharField(max_length=20, choices=TipoVeiculo.choices, blank=True, null=True)
    modelo_veiculo = models.CharField(max_length=120, blank=True)
    placa = models.CharField(max_length=8, blank=True)
    inicio = models.DateTimeField()
    fim = models.DateTimeField()
    preco_cobrado = models.DecimalField(max_digits=8, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    forma_pagamento = models.CharField(max_length=64, blank=True)
    sinal_recebido = models.BooleanField(default=False)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDENTE)
    observacoes = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["inicio"]
        verbose_name = "agendamento"
        verbose_name_plural = "agendamentos"
        constraints = [
            models.CheckConstraint(condition=models.Q(fim__gt=models.F("inicio")), name="agendamento_fim_depois_inicio"),
        ]

    def clean(self):
        if self.inicio and self.fim and self.fim <= self.inicio:
            raise ValidationError({"fim": "O término precisa ser posterior ao início."})
        if self.inicio and self.fim and self.status != self.Status.CANCELADO:
            conflitos = Agendamento.objects.filter(inicio__lt=self.fim, fim__gt=self.inicio)
            conflitos = conflitos.exclude(status=self.Status.CANCELADO)
            if self.pk:
                conflitos = conflitos.exclude(pk=self.pk)
            if conflitos.exists():
                raise ValidationError("Este horário conflita com outro agendamento. Escolha outro horário.")

    def __str__(self):
        return f"{self.cliente.nome} — {self.servico.nome} ({self.inicio:%d/%m/%Y %H:%M})"

    @property
    def sinal_valor(self):
        return (self.preco_cobrado / Decimal("2")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
