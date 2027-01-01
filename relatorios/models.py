from django.db import models


class ConfiguracaoSite(models.Model):
    endereco = models.CharField(max_length=255, blank=True)
    instagram_url = models.URLField(blank=True)
    maps_url = models.URLField(blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "contato público do site"
        verbose_name_plural = "contatos públicos do site"

    def __str__(self):
        return "Contato público do site"


class GaleriaAntesDepois(models.Model):
    titulo = models.CharField(max_length=120)
    descricao = models.CharField(max_length=240, blank=True)
    imagem_antes_url = models.URLField()
    imagem_depois_url = models.URLField()
    ordem = models.PositiveSmallIntegerField(default=0)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["ordem", "pk"]
        verbose_name = "comparativo antes e depois"
        verbose_name_plural = "galeria antes e depois"

    def __str__(self):
        return self.titulo
