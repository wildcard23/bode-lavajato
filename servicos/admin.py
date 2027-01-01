from django.contrib import admin

from .models import PrecoServico, Servico


class PrecoServicoInline(admin.TabularInline):
    model = PrecoServico
    extra = 4
    fields = ("tipo_veiculo", "preco", "duracao_minutos", "ativo")


@admin.register(Servico)
class ServicoAdmin(admin.ModelAdmin):
    list_display = ("nome", "duracao_minutos", "disponivel")
    list_filter = ("disponivel",)
    search_fields = ("nome", "descricao")
    fields = ("nome", "descricao", "duracao_minutos", "disponivel")
    inlines = (PrecoServicoInline,)
