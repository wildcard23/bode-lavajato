from django.db import migrations


def add_wax_and_polish_services(apps, schema_editor):
    Service = apps.get_model("servicos", "Servico")
    VehiclePrice = apps.get_model("servicos", "PrecoServico")
    database = schema_editor.connection.alias
    services = (
        ("Enceramento automotivo", "Enceramento automotivo. Consulte a equipe para valores."),
        ("Polimento automotivo", "Polimento automotivo. Consulte a equipe para valores."),
    )
    vehicle_types = ("hatch", "sedan", "suv", "caminhonete", "moto")

    for name, description in services:
        service, _created = Service.objects.using(database).get_or_create(
            nome=name,
            defaults={
                "descricao": description,
                "preco": 0,
                "duracao_minutos": 60,
                "disponivel": True,
            },
        )
        for vehicle_type in vehicle_types:
            VehiclePrice.objects.using(database).get_or_create(
                servico_id=service.pk,
                tipo_veiculo=vehicle_type,
                defaults={"preco": 0, "duracao_minutos": 60, "ativo": True},
            )


class Migration(migrations.Migration):

    dependencies = [
        ("servicos", "0005_precoservico_ativo_precoservico_duracao_minutos_and_more"),
    ]

    operations = [
        migrations.RunPython(add_wax_and_polish_services, migrations.RunPython.noop),
    ]
