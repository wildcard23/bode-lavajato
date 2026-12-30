import unicodedata
from decimal import Decimal

from django.db import migrations, models
import django.core.validators
import django.db.models.deletion


def seed_vehicle_prices(apps, schema_editor):
    Service = apps.get_model("servicos", "Servico")
    VehiclePrice = apps.get_model("servicos", "PrecoServico")
    database = schema_editor.connection.alias
    types = ("hatch", "sedan", "suv", "caminhonete")
    configured = {
        "lavagem simples": ("40.00", "50.00", "60.00", "70.00"),
        "lavagem completa": ("70.00", "80.00", "100.00", "120.00"),
        "higienizacao": ("180.00", "220.00", "260.00", "300.00"),
    }

    for service in Service.objects.using(database).all():
        normalized_name = unicodedata.normalize("NFKD", service.nome)
        normalized_name = normalized_name.encode("ascii", "ignore").decode("ascii").casefold()
        prices = configured.get(normalized_name, (str(service.preco),) * len(types))
        for vehicle_type, value in zip(types, prices):
            VehiclePrice.objects.using(database).get_or_create(
                servico_id=service.pk,
                tipo_veiculo=vehicle_type,
                defaults={"preco": Decimal(value)},
            )


class Migration(migrations.Migration):
    dependencies = [
        ("servicos", "0003_horario_ate_meio_dia"),
    ]

    operations = [
        migrations.CreateModel(
            name="PrecoServico",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tipo_veiculo", models.CharField(choices=[("hatch", "Hatch"), ("sedan", "Sedan"), ("suv", "SUV"), ("caminhonete", "Caminhonete")], max_length=20)),
                ("preco", models.DecimalField(decimal_places=2, max_digits=8, validators=[django.core.validators.MinValueValidator(0)])),
                ("servico", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="precos_veiculo", to="servicos.servico")),
            ],
            options={
                "verbose_name": "pre\u00e7o por ve\u00edculo",
                "verbose_name_plural": "pre\u00e7os por ve\u00edculo",
                "ordering": ["servico__nome", "tipo_veiculo"],
            },
        ),
        migrations.RunPython(seed_vehicle_prices, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="precoservico",
            constraint=models.UniqueConstraint(fields=("servico", "tipo_veiculo"), name="preco_servico_tipo_veiculo_unico"),
        ),
    ]
