from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from agendamentos.models import Agendamento
from servicos.models import Servico
from .models import Cliente


class ClientPanelTests(TestCase):
    def test_staff_can_search_clients_and_open_appointment_history(self):
        response = self.client.get(reverse("client-list"))
        self.assertEqual(response.status_code, 302)

        user = get_user_model().objects.create_user(username="equipe-clientes", is_staff=True)
        self.client.force_login(user)
        client = Cliente.objects.create(
            nome="Cliente da equipe",
            telefone="+5511999997654",
            email="cliente@example.com",
        )
        service = Servico.objects.create(nome="Lavagem cliente", preco="55.00", duracao_minutos=30)
        start = timezone.now() + timedelta(days=1)
        Agendamento.objects.create(
            cliente=client,
            servico=service,
            inicio=start,
            fim=start + timedelta(minutes=30),
            preco_cobrado=service.preco,
        )

        response = self.client.get(reverse("client-list"), {"q": "Cliente da equipe"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cliente@example.com")
        self.assertEqual(response.context["clientes"].count(), 1)

        response = self.client.get(reverse("client-detail", args=[client.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Lavagem cliente")
        self.assertContains(response, "R$ 55,00")
