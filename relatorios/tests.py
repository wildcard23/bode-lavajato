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
from .models import ConfiguracaoSite, GaleriaAntesDepois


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
        self.assertEqual(home.content.count(b"Acesso da equipe"), 2)
        self.assertLess(home.content.index(b"Acesso da equipe"), home.content.index(b"<main>"))
        self.assertContains(home, "data-whatsapp-phone=\"5511999999999\"")
        self.assertContains(home, 'href="https://wa.me/5511999999999"')
        self.assertContains(home, "Horário de funcionamento")
        self.assertContains(home, "Seu carro")
        self.assertContains(home, "brilhando como novo!")
        self.assertContains(home, "Continuar no WhatsApp")
        self.assertContains(home, "Falar com a equipe")
        self.assertContains(booking, "Como prefere pagar?")
        self.assertContains(booking, "Pix")

    @override_settings(WHATSAPP_PUBLIC_PHONE="5584998371177")
    def test_public_pages_use_the_configured_bodinho_whatsapp(self):
        home = self.client.get(reverse("home"))
        booking = self.client.get(reverse("booking"))
        self.assertContains(home, 'href="https://wa.me/5584998371177"')
        self.assertContains(booking, 'data-whatsapp-phone="5584998371177"')

    def test_staff_session_can_still_see_public_pages(self):
        user = get_user_model().objects.create_user(username="public-page-staff", is_staff=True)
        self.client.force_login(user)
        with override_settings(PAYMENT_METHODS=["Pix", "Cartão"]):
            home = self.client.get(reverse("home"))
            booking = self.client.get(reverse("booking"))
        self.assertContains(home, "Seu carro")
        self.assertContains(home, "brilhando como novo!")
        self.assertContains(home, "brand-logo")
        self.assertContains(home, "Pix")
        self.assertEqual(home.content.count(b"Acesso da equipe"), 2)
        self.assertLess(home.content.index(b"Acesso da equipe"), home.content.index(b"<main>"))
        self.assertNotContains(home, "Falar com a equipe")
        self.assertContains(booking, "Como prefere pagar?")
        self.assertContains(booking, "Cartão")

    def test_home_shows_price_pending_services_without_booking_them(self):
        wax = Servico.objects.get(nome="Enceramento automotivo")
        polish = Servico.objects.get(nome="Polimento automotivo")
        detailed = Servico.objects.get(nome="Lavagem detalhada")
        engine = Servico.objects.get(nome="Limpeza de motor")
        self.assertFalse(wax.disponivel_para_agendamento)
        self.assertFalse(polish.disponivel_para_agendamento)
        self.assertFalse(detailed.disponivel_para_agendamento)
        self.assertFalse(engine.disponivel_para_agendamento)
        self.assertTrue(all(price.preco == 0 for price in wax.precos_veiculo.all()))

        home = self.client.get(reverse("home"))
        booking = self.client.get(reverse("booking"))
        self.assertContains(home, "Tabela de preços")
        self.assertContains(home, "Enceramento automotivo")
        self.assertContains(home, "Polimento automotivo")
        self.assertContains(home, "Lavagem detalhada")
        self.assertContains(home, "Limpeza de motor")
        self.assertContains(home, "A definir")
        self.assertContains(home, "Ainda não há fotos de antes e depois publicadas.")
        self.assertNotContains(booking, "Enceramento automotivo")
        self.assertNotContains(booking, "Polimento automotivo")
        self.assertNotContains(booking, "Lavagem detalhada")
        self.assertNotContains(booking, "Limpeza de motor")

    def test_staff_can_configure_public_contact_and_real_gallery_photos(self):
        user = get_user_model().objects.create_user(username="site-manager", is_staff=True)
        self.client.force_login(user)
        response = self.client.post(
            reverse("account-settings"),
            {
                "save_site_contact": "1",
                "site-endereco": "Rua Exemplo, 123",
                "site-instagram_url": "https://www.instagram.com/lavajatodobode/",
                "site-maps_url": "https://maps.google.com/?q=example",
            },
        )
        self.assertRedirects(response, reverse("account-settings"))
        self.assertEqual(ConfiguracaoSite.objects.get(pk=1).endereco, "Rua Exemplo, 123")

        GaleriaAntesDepois.objects.create(
            titulo="Hatch azul",
            imagem_antes_url="https://images.example/antes.jpg",
            imagem_depois_url="https://images.example/depois.jpg",
        )
        home = self.client.get(reverse("home"))
        self.assertContains(home, "Rua Exemplo, 123")
        self.assertContains(home, "Visitar Instagram")
        self.assertContains(home, "Abrir no Google Maps")
        self.assertContains(home, "Hatch azul")
        self.assertContains(home, "https://images.example/antes.jpg")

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
