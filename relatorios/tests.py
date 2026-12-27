from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from agendamentos.models import Agendamento
from agendamentos.models import ConfiguracaoPagamento
from clientes.models import Cliente
from servicos.models import Servico


class DashboardTests(TestCase):
    def test_public_home_and_booking_pages_render(self):
        with override_settings(
            PAYMENT_METHODS=["Pix", "Cartão"],
            WHATSAPP_PUBLIC_PHONE="5511999999999",
        ):
            home = self.client.get(reverse("home"))
            booking = self.client.get(reverse("booking"))
        self.assertEqual(home.status_code, 200)
        self.assertEqual(booking.status_code, 200)
        self.assertContains(home, "FORMAS DE PAGAMENTO")
        self.assertContains(home, "Cartão")
        self.assertEqual(home.content.count(b"Acesso da equipe"), 1)
        self.assertLess(home.content.index(b"Acesso da equipe"), home.content.index(b"<main>"))
        self.assertContains(home, "data-whatsapp-phone=\"5511999999999\"")
        self.assertContains(home, "Continuar no WhatsApp")
        self.assertContains(home, "Falar com a equipe")
        self.assertContains(booking, "Como prefere pagar?")
        self.assertContains(booking, "Pix")

    def test_staff_session_can_still_see_public_pages(self):
        user = get_user_model().objects.create_user(username="public-page-staff", is_staff=True)
        self.client.force_login(user)
        with override_settings(PAYMENT_METHODS=["Pix", "Cartão"]):
            home = self.client.get(reverse("home"))
            booking = self.client.get(reverse("booking"))
        self.assertContains(home, "Seu carro limpo.")
        self.assertContains(home, "Pix")
        self.assertEqual(home.content.count(b"Acesso da equipe"), 1)
        self.assertLess(home.content.index(b"Acesso da equipe"), home.content.index(b"<main>"))
        self.assertNotContains(home, "Falar com a equipe")
        self.assertContains(booking, "Como prefere pagar?")
        self.assertContains(booking, "Cartão")

    def test_dashboard_requires_staff_and_calculates_completed_revenue(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)

        user = get_user_model().objects.create_user(username="manager", password="safe-test-password", is_staff=True)
        self.client.force_login(user)
        customer = Cliente.objects.create(nome="Dani", telefone="+5511999991112")
        service = Servico.objects.create(nome="Serviço faturado", preco="80.00", duracao_minutos=60)
        start = timezone.now() + timedelta(days=1)
        Agendamento.objects.create(
            cliente=customer,
            servico=service,
            inicio=start,
            fim=start + timedelta(hours=1),
            preco_cobrado=Decimal("65.00"),
            status=Agendamento.Status.CONCLUIDO,
        )

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["clientes_total"], 1)
        self.assertEqual(response.context["servicos_realizados"], 1)
        self.assertEqual(response.context["faturamento"], Decimal("65.00"))

        report_response = self.client.get(reverse("reports"))
        self.assertEqual(report_response.status_code, 200)
        self.assertEqual(report_response.context["faturamento_total"], Decimal("65.00"))
        self.assertContains(report_response, "Últimos atendimentos")

    def test_staff_can_save_pix_key_from_faturamento(self):
        response = self.client.post(reverse("save-pix-key"), {"chave_pix": "pix@example.com"})
        self.assertEqual(response.status_code, 302)

        user = get_user_model().objects.create_user(username="pix-manager", is_staff=True)
        self.client.force_login(user)
        response = self.client.post(reverse("save-pix-key"), {"chave_pix": "pix@example.com"})
        self.assertRedirects(response, reverse("billing"))
        self.assertEqual(ConfiguracaoPagamento.objects.get(pk=1).chave_pix, "pix@example.com")

        report_response = self.client.get(reverse("reports"))
        self.assertContains(report_response, "Chave Pix do estabelecimento")
        self.assertContains(report_response, "pix@example.com")
