from django.conf import settings
from django.db import models


class Conversa(models.Model):
    class Canal(models.TextChoices):
        WHATSAPP = "whatsapp", "WhatsApp"
        SITE = "site", "Site"

    telefone = models.CharField(max_length=20, unique=True, null=True, blank=True)
    canal = models.CharField(max_length=12, choices=Canal.choices, default=Canal.WHATSAPP)
    nome_site = models.CharField(max_length=120, blank=True)
    site_token = models.UUIDField(unique=True, null=True, blank=True)
    cliente = models.ForeignKey("clientes.Cliente", null=True, blank=True, on_delete=models.SET_NULL, related_name="conversas")
    bot_ativo = models.BooleanField(default=True)
    estado = models.JSONField(default=dict, blank=True)
    atualizada_em = models.DateTimeField(auto_now=True)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-atualizada_em"]
        verbose_name = "conversa"
        verbose_name_plural = "conversas"

    def __str__(self):
        return self.telefone or self.nome_site or f"Conversa {self.pk or ''}"


class Mensagem(models.Model):
    class Direcao(models.TextChoices):
        ENTRADA = "entrada", "Recebida"
        SAIDA = "saida", "Enviada"
        INTERNA = "interna", "Nota interna"

    conversa = models.ForeignKey(Conversa, on_delete=models.CASCADE, related_name="mensagens")
    direcao = models.CharField(max_length=8, choices=Direcao.choices)
    conteudo = models.TextField()
    id_whatsapp = models.CharField(max_length=128, unique=True, null=True, blank=True)
    entrega = models.CharField(
        max_length=10,
        choices=[("pendente", "Pendente"), ("enviada", "Enviada"), ("falhou", "Falhou")],
        default="enviada",
    )
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["criada_em"]
        verbose_name = "mensagem"
        verbose_name_plural = "mensagens"

    def __str__(self):
        return f"{self.get_direcao_display()} — {self.conteudo[:50]}"


class ConfiguracaoWhatsApp(models.Model):
    numero_publico = models.CharField(max_length=15, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuração pública do WhatsApp"
        verbose_name_plural = "configurações públicas do WhatsApp"

    def __str__(self):
        return "Número público do WhatsApp"


def public_whatsapp_phone():
    number = ConfiguracaoWhatsApp.objects.filter(pk=1).values_list("numero_publico", flat=True).first()
    return number if number is not None else settings.WHATSAPP_PUBLIC_PHONE
