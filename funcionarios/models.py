from django.conf import settings
from django.db import models


class Funcionario(models.Model):
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil_funcionario")
    telefone = models.CharField(max_length=20, blank=True)
    cargo = models.CharField(max_length=80, default="Atendente")
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["usuario__first_name", "usuario__username"]
        verbose_name = "funcionário"
        verbose_name_plural = "funcionários"

    def __str__(self):
        return self.usuario.get_full_name() or self.usuario.get_username()
