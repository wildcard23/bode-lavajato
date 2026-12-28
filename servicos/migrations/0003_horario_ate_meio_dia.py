from django.db import migrations


def set_business_hours(apps, schema_editor):
    BusinessHours = apps.get_model("agendamentos", "HorarioFuncionamento")
    for weekday in range(7):
        BusinessHours.objects.update_or_create(
            dia_semana=weekday,
            defaults={
                "abre": "08:00",
                "fecha": "12:00",
                "aberto": weekday != 6,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("servicos", "0002_catalogo_inicial"),
    ]

    operations = [
        migrations.RunPython(set_business_hours, migrations.RunPython.noop),
    ]
