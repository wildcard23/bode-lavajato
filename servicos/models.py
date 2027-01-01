from django.core.validators import MinValueValidator
from django.db import models


class TipoVeiculo(models.TextChoices):
    HATCH = "hatch", "Hatch"
    SEDAN = "sedan", "Sedan"
    SUV = "suv", "SUV"
    CAMINHONETE = "caminhonete", "Caminhonete"
    MOTO = "moto", "Moto"


class Servico(models.Model):
    nome = models.CharField(max_length=100, unique=True)
    descricao = models.TextField(blank=True)
    preco = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    duracao_minutos = models.PositiveSmallIntegerField(default=60)
    disponivel = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "servi\u00e7o"
        verbose_name_plural = "servi\u00e7os"

    def __str__(self):
        return self.nome

    def preco_para(self, tipo_veiculo):
        return self.precos_veiculo.filter(tipo_veiculo=tipo_veiculo).values_list("preco", flat=True).first()

    @property
    def preco_minimo(self):
        prices = [
            price.preco for price in self.precos_veiculo.all()
            if price.ativo and price.preco > 0
        ]
        return min(prices) if prices else None

    @property
    def disponivel_para_agendamento(self):
        return any(
            price.ativo and price.preco > 0
            for price in self.precos_veiculo.all()
        )

    @property
    def preco_moto(self):
        return self.precos_veiculo.filter(
            tipo_veiculo=TipoVeiculo.MOTO,
            ativo=True,
        ).values_list("preco", flat=True).first()

    @property
    def duracao_moto(self):
        return self.precos_veiculo.filter(
            tipo_veiculo=TipoVeiculo.MOTO,
            ativo=True,
        ).values_list("duracao_minutos", flat=True).first()


class PrecoServico(models.Model):
    servico = models.ForeignKey(Servico, on_delete=models.CASCADE, related_name="precos_veiculo")
    tipo_veiculo = models.CharField(max_length=20, choices=TipoVeiculo.choices)
    preco = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    duracao_minutos = models.PositiveSmallIntegerField(default=60)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["servico__nome", "tipo_veiculo"]
        constraints = [
            models.UniqueConstraint(
                fields=("servico", "tipo_veiculo"),
                name="preco_servico_tipo_veiculo_unico",
            ),
        ]
        verbose_name = "pre\u00e7o por ve\u00edculo"
        verbose_name_plural = "pre\u00e7os por ve\u00edculo"

    def __str__(self):
        return f"{self.servico.nome} - {self.get_tipo_veiculo_display()}"
