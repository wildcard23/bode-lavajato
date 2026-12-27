from django.core.validators import RegexValidator
from django.db import models


class Cliente(models.Model):
    nome = models.CharField(max_length=120)
    telefone = models.CharField(
        max_length=16,
        unique=True,
        validators=[RegexValidator(r"^\+[1-9]\d{7,14}$", "Informe o telefone no formato internacional, por exemplo +5511999999999.")],
    )
    email = models.EmailField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "cliente"
        verbose_name_plural = "clientes"

    def __str__(self):
        return f"{self.nome} ({self.telefone})"
