from django.db import migrations


def create_initial_data(apps, schema_editor):
    Service = apps.get_model("servicos", "Servico")
    BusinessHours = apps.get_model("agendamentos", "HorarioFuncionamento")
    services = [
        ("Lavagem simples", "Lavagem externa cuidadosa para o dia a dia.", 30),
        ("Lavagem completa", "Limpeza externa e interna para renovar o carro.", 60),
        ("Higienização", "Higienização detalhada do interior do veículo.", 120),
    ]
    for name, description, duration in services:
        Service.objects.get_or_create(
            nome=name,
            defaults={
                "descricao": description,
                "preco": 0,
                "duracao_minutos": duration,
                "disponivel": True,
            },
        )
    for weekday in range(7):
        closing = "14:00" if weekday == 5 else "12:00" if weekday == 6 else "18:00"
        BusinessHours.objects.get_or_create(
            dia_semana=weekday,
            defaults={"abre": "08:00", "fecha": closing, "aberto": weekday != 6},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("agendamentos", "0001_initial"),
        ("servicos", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_initial_data, migrations.RunPython.noop),
    ]
