from django.contrib import admin
from .models import Servico


@admin.register(Servico)
class ServicoAdmin(admin.ModelAdmin):
    list_display = ("nome", "preco", "duracao_minutos", "disponivel")
    list_filter = ("disponivel",)
    search_fields = ("nome", "descricao")
