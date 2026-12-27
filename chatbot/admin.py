from django.contrib import admin
from .models import Conversa, Mensagem


class MensagemInline(admin.TabularInline):
    model = Mensagem
    extra = 0
    readonly_fields = ("direcao", "conteudo", "id_whatsapp", "criada_em")
    can_delete = False


@admin.register(Conversa)
class ConversaAdmin(admin.ModelAdmin):
    list_display = ("canal", "telefone", "nome_site", "cliente", "bot_ativo", "atualizada_em")
    list_filter = ("canal", "bot_ativo")
    search_fields = ("telefone", "nome_site", "cliente__nome")
    inlines = [MensagemInline]
