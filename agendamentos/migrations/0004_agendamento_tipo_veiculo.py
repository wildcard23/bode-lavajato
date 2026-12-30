from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("agendamentos", "0003_configuracaopagamento_agendamento_sinal_recebido"),
        ("servicos", "0004_precos_por_veiculo"),
    ]

    operations = [
        migrations.AddField(
            model_name="agendamento",
            name="tipo_veiculo",
            field=models.CharField(
                blank=True,
                choices=[("hatch", "Hatch"), ("sedan", "Sedan"), ("suv", "SUV"), ("caminhonete", "Caminhonete")],
                max_length=20,
                null=True,
            ),
        ),
    ]
