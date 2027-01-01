from django.contrib import admin

from .models import ConfiguracaoSite, GaleriaAntesDepois


@admin.register(ConfiguracaoSite)
class ConfiguracaoSiteAdmin(admin.ModelAdmin):
    list_display = ("endereco", "instagram_url", "maps_url", "atualizado_em")


@admin.register(GaleriaAntesDepois)
class GaleriaAntesDepoisAdmin(admin.ModelAdmin):
    list_display = ("titulo", "ordem", "ativo")
    list_editable = ("ordem", "ativo")
    list_filter = ("ativo",)
    search_fields = ("titulo", "descricao")
