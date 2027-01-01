from django.contrib import admin
from .models import Agendamento, HorarioFuncionamento


@admin.register(Agendamento)
class AgendamentoAdmin(admin.ModelAdmin):
    list_display = (
        "inicio",
        "cliente",
        "servico",
        "tipo_veiculo",
        "placa",
        "forma_pagamento",
        "preco_cobrado",
        "sinal_recebido",
        "status",
        "fim",
    )
    list_filter = ("status", "servico", "inicio")
    search_fields = ("cliente__nome", "cliente__telefone")
    date_hierarchy = "inicio"
    autocomplete_fields = ("cliente", "servico")


@admin.register(HorarioFuncionamento)
class HorarioFuncionamentoAdmin(admin.ModelAdmin):
    list_display = ("dia_semana", "abre", "fecha", "aberto")
    list_editable = ("abre", "fecha", "aberto")
