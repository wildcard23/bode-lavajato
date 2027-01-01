from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import PrecoServico, Servico, TipoVeiculo


class ServiceManagementTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="equipe",
            password="senha-teste",
            is_staff=True,
        )
        self.client.force_login(self.user)

    def test_staff_can_open_service_management(self):
        response = self.client.get(reverse("service-management"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "servicos/servicos.html")

    def test_staff_can_create_service_and_vehicle_prices(self):
        response = self.client.post(
            reverse("service-management"),
            {
                "nome": "Lavagem express",
                "descricao": "Lavagem rápida",
                "preco": "20.00",
                "duracao_minutos": "30",
                "disponivel": "on",
            },
        )
        self.assertRedirects(response, reverse("service-management"))
        service = Servico.objects.get(nome="Lavagem express")
        self.assertEqual(PrecoServico.objects.filter(servico=service).count(), len(TipoVeiculo.values))

    def test_staff_can_toggle_service_availability(self):
        service = Servico.objects.create(
            nome="Lavagem teste",
            preco="20.00",
            duracao_minutos=30,
            disponivel=True,
        )
        response = self.client.post(reverse("service-toggle", args=[service.pk]))
        self.assertRedirects(response, reverse("service-management"))
        service.refresh_from_db()
        self.assertFalse(service.disponivel)
