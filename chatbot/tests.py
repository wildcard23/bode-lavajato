import hashlib
import hmac
import json
from datetime import datetime, time, timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from agendamentos.models import Agendamento, HorarioFuncionamento
from clientes.models import Cliente
from funcionarios.models import Funcionario
from servicos.models import PrecoServico, Servico
from .models import Conversa, Mensagem
from .services import MENU, WhatsAppAPIError, process_inbound, send_whatsapp_text


class WhatsAppWebhookTests(TestCase):
    def test_get_verification_uses_configured_token(self):
        with override_settings(WHATSAPP_VERIFY_TOKEN="verify-me"):
            response = self.client.get(
                reverse("whatsapp-webhook"),
                {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "challenge"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"challenge")

    def test_post_rejects_missing_or_invalid_signature(self):
        body = json.dumps({"object": "whatsapp_business_account", "entry": []}).encode()
        with override_settings(WHATSAPP_APP_SECRET="app-secret"):
            response = self.client.post(
                reverse("whatsapp-webhook"),
                data=body,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256="sha256=bad",
            )
        self.assertEqual(response.status_code, 403)

    def test_signed_webhook_rejects_malformed_entries(self):
        body = json.dumps({"object": "whatsapp_business_account", "entry": "not-a-list"}).encode()
        signature = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
        with override_settings(WHATSAPP_APP_SECRET="app-secret"):
            response = self.client.post(
                reverse("whatsapp-webhook"),
                data=body,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256=signature,
            )
        self.assertEqual(response.status_code, 400)

    def test_signed_inbound_is_saved_and_failed_reply_can_be_retried(self):
        body = json.dumps(
            {
                "object": "whatsapp_business_account",
                "entry": [{"changes": [{"value": {"messages": [{
                    "from": "5511999994444",
                    "id": "wamid.test-message",
                    "type": "text",
                    "text": {"body": "oi"},
                }]}}]}],
            }
        ).encode()
        signature = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
        with override_settings(
            WHATSAPP_APP_SECRET="app-secret",
            WHATSAPP_ACCESS_TOKEN="",
            WHATSAPP_PHONE_NUMBER_ID="",
        ):
            first = self.client.post(
                reverse("whatsapp-webhook"),
                data=body,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256=signature,
            )
            retry = self.client.post(
                reverse("whatsapp-webhook"),
                data=body,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256=signature,
            )
        self.assertEqual(first.status_code, 502)
        self.assertEqual(retry.status_code, 502)
        self.assertEqual(Mensagem.objects.filter(direcao=Mensagem.Direcao.ENTRADA).count(), 1)
        self.assertEqual(Mensagem.objects.filter(direcao=Mensagem.Direcao.SAIDA, entrega="falhou").count(), 1)
        self.assertIn("Seja bem-vindo", Mensagem.objects.get(direcao=Mensagem.Direcao.SAIDA).conteudo)
        self.assertTrue(Cliente.objects.filter(telefone="+5511999994444").exists())


class WhatsAppConversationTests(TestCase):
    def test_menu_contains_requested_choices(self):
        conversation = Conversa.objects.create(telefone="+5511999995555")
        self.assertEqual(process_inbound(conversation, "oi"), MENU)
        self.assertIn("1. Lavagem simples.", MENU)
        self.assertIn("7. Falar com atendente.", MENU)

    @patch("chatbot.services.send_mail")
    def test_human_handoff_pauses_bot_and_notifies_active_staff(self, send_mail_mock):
        user = get_user_model().objects.create_user(
            username="atendente",
            email="equipe@example.com",
            is_staff=True,
        )
        Funcionario.objects.create(usuario=user, ativo=True)
        conversation = Conversa.objects.create(telefone="+5511999996666")
        answer = process_inbound(conversation, "7")
        conversation.refresh_from_db()
        self.assertFalse(conversation.bot_ativo)
        self.assertIn("equipe", answer)
        send_mail_mock.assert_called_once()
        self.assertIsNone(process_inbound(conversation, "oi"))
        send_mail_mock.assert_called_once()

    def test_customer_can_cancel_future_booking_by_whatsapp(self):
        day = timezone.localdate() + timedelta(days=2)
        customer = Cliente.objects.create(nome="Beto", telefone="+5511999997777")
        service = Servico.objects.create(nome="Serviço cancelamento", preco="20.00", duracao_minutos=60)
        start = timezone.make_aware(datetime.combine(day, time(9)))
        appointment = Agendamento.objects.create(
            cliente=customer,
            servico=service,
            inicio=start,
            fim=start + timedelta(hours=1),
            preco_cobrado=service.preco,
        )
        conversation = Conversa.objects.create(telefone=customer.telefone, cliente=customer)
        prompt = process_inbound(conversation, "cancelar")
        self.assertIn(f"#{appointment.pk}", prompt)
        prompt = process_inbound(conversation, "1")
        self.assertIn("Confirma cancelar", prompt)
        process_inbound(conversation, "sim")
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, Agendamento.Status.CANCELADO)

    def test_customer_can_reschedule_without_losing_the_existing_booking(self):
        target_day = timezone.localdate() + timedelta(days=2)
        old_day = timezone.localdate() + timedelta(days=4)
        HorarioFuncionamento.objects.update_or_create(
            dia_semana=target_day.weekday(),
            defaults={"abre": time(8), "fecha": time(12), "aberto": True},
        )
        customer = Cliente.objects.create(nome="Cris", telefone="+5511999998888")
        service = Servico.objects.create(nome="Serviço remarcação", preco="45.00", duracao_minutos=60)
        old_start = timezone.make_aware(datetime.combine(old_day, time(10)))
        appointment = Agendamento.objects.create(
            cliente=customer,
            servico=service,
            inicio=old_start,
            fim=old_start + timedelta(hours=1),
            preco_cobrado=service.preco,
        )
        conversation = Conversa.objects.create(telefone=customer.telefone, cliente=customer)
        process_inbound(conversation, "remarcar")
        process_inbound(conversation, "1")
        process_inbound(conversation, target_day.strftime("%d/%m/%Y"))
        prompt = process_inbound(conversation, "08:00")
        self.assertIn("Confirma a remarcação", prompt)
        process_inbound(conversation, "sim")
        appointment.refresh_from_db()
        self.assertEqual(timezone.localtime(appointment.inicio).date(), target_day)
        self.assertEqual(timezone.localtime(appointment.inicio).time(), time(8))

    def test_outbound_text_is_blocked_after_customer_service_window(self):
        conversation = Conversa.objects.create(telefone="+5511999999999")
        incoming = Mensagem.objects.create(
            conversa=conversation,
            direcao=Mensagem.Direcao.ENTRADA,
            conteudo="Oi",
        )
        Mensagem.objects.filter(pk=incoming.pk).update(criada_em=timezone.now() - timedelta(hours=25))
        with self.assertRaises(WhatsAppAPIError):
            send_whatsapp_text(conversation, "Resposta")
        self.assertEqual(
            Mensagem.objects.get(conversa=conversation, direcao=Mensagem.Direcao.SAIDA).entrega,
            "falhou",
        )

    @patch("chatbot.services.urllib.request.urlopen")
    def test_outbound_text_uses_cloud_api_and_records_provider_id(self, urlopen_mock):
        response = MagicMock()
        response.read.return_value = b'{"messages":[{"id":"wamid.sent"}]}'
        urlopen_mock.return_value.__enter__.return_value = response
        conversation = Conversa.objects.create(telefone="+5511999999998")
        Mensagem.objects.create(
            conversa=conversation,
            direcao=Mensagem.Direcao.ENTRADA,
            conteudo="Oi",
        )
        with override_settings(
            WHATSAPP_ACCESS_TOKEN="test-token",
            WHATSAPP_PHONE_NUMBER_ID="phone-id",
            WHATSAPP_API_VERSION="v23.0",
        ):
            sent = send_whatsapp_text(conversation, "Olá")
        request = urlopen_mock.call_args.args[0]
        self.assertEqual(request.full_url, "https://graph.facebook.com/v23.0/phone-id/messages")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")
        self.assertEqual(json.loads(request.data)["to"], "5511999999998")
        self.assertEqual(sent.id_whatsapp, "wamid.sent")
        self.assertEqual(sent.entrega, "enviada")

    def test_customer_can_book_by_whatsapp(self):
        conversation = Conversa.objects.create(telefone="+5511999991234")
        process_inbound(conversation, "5")
        vehicle_prompt = process_inbound(conversation, "Eva Cliente")
        self.assertIn("Qual tipo de veículo", vehicle_prompt)
        process_inbound(conversation, "1")
        service_prompt = process_inbound(conversation, "1")
        self.assertIn("Lavagem simples", service_prompt)
        day = timezone.localdate() + timedelta(days=1)
        while day.weekday() == 6:
            day += timedelta(days=1)
        process_inbound(conversation, day.strftime("%d/%m/%Y"))
        conversation.refresh_from_db()
        slot = conversation.estado["times"][0]
        process_inbound(conversation, slot)
        prompt = process_inbound(conversation, "sim")
        self.assertIn("Agendamento confirmado", prompt)
        appointment = Agendamento.objects.get(cliente__telefone=conversation.telefone)
        self.assertEqual(appointment.servico.nome, "Lavagem simples")
        self.assertEqual(appointment.status, Agendamento.Status.PENDENTE)

    def test_booking_flow_reoffers_date_if_slot_is_taken_during_confirmation(self):
        day = timezone.localdate() + timedelta(days=2)
        HorarioFuncionamento.objects.update_or_create(
            dia_semana=day.weekday(),
            defaults={"abre": time(8), "fecha": time(12), "aberto": True},
        )
        service = Servico.objects.create(nome="Serviço concorrente", preco="30.00", duracao_minutos=60)
        PrecoServico.objects.create(servico=service, tipo_veiculo="hatch", preco="30.00")
        other_customer = Cliente.objects.create(nome="Outro", telefone="+5511999994321")
        start = timezone.make_aware(datetime.combine(day, time(8)))
        Agendamento.objects.create(
            cliente=other_customer,
            servico=service,
            inicio=start,
            fim=start + timedelta(hours=1),
            preco_cobrado=service.preco,
        )
        conversation = Conversa.objects.create(
            telefone="+5511999994322",
            estado={
                "flow": "booking",
                "step": "confirm",
                "name": "Cliente",
                "service_id": service.pk,
                "tipo_veiculo": "hatch",
                "preco": "30.00",
                "date": day.isoformat(),
                "time": "08:00",
                "times": ["08:00"],
            },
        )
        answer = process_inbound(conversation, "sim")
        conversation.refresh_from_db()
        self.assertIn("indisponível", answer)
        self.assertEqual(conversation.estado["step"], "date")
        process_inbound(conversation, day.strftime("%d/%m/%Y"))
        conversation.refresh_from_db()
        self.assertEqual(conversation.estado["step"], "time")
        self.assertNotIn("08:00", conversation.estado["times"])


class SiteChatTests(TestCase):
    def test_chat_widget_offers_booking_by_site_and_whatsapp(self):
        with override_settings(WHATSAPP_PUBLIC_PHONE="5584998371177"):
            response = self.client.get(reverse("home"))

        self.assertContains(response, "Agendar pelo site")
        self.assertContains(response, reverse("booking"))
        self.assertContains(response, "Agendar pelo WhatsApp")
        self.assertContains(response, "https://wa.me/5584998371177?")

    def test_staff_inbox_lists_site_and_whatsapp_conversations_together(self):
        site_conversation = Conversa.objects.create(
            canal=Conversa.Canal.SITE,
            nome_site="Visitante do site",
        )
        whatsapp_conversation = Conversa.objects.create(
            telefone="+5511999991234",
            canal=Conversa.Canal.WHATSAPP,
        )
        Mensagem.objects.create(
            conversa=site_conversation,
            direcao=Mensagem.Direcao.ENTRADA,
            conteudo="Quero agendar pelo site",
        )
        Mensagem.objects.create(
            conversa=whatsapp_conversation,
            direcao=Mensagem.Direcao.ENTRADA,
            conteudo="Quero agendar pelo WhatsApp",
        )
        staff = get_user_model().objects.create_user(username="unified-inbox-staff", is_staff=True)
        self.client.force_login(staff)

        response = self.client.get(reverse("whatsapp-inbox"))

        self.assertContains(response, "Visitante do site")
        self.assertContains(response, "Quero agendar pelo site")
        self.assertContains(response, "+5511999991234")
        self.assertContains(response, "WhatsApp · Bot")

    def test_site_messages_enter_the_shared_staff_inbox_and_stay_in_the_visitor_session(self):
        visitor = Client()
        response = visitor.post(
            reverse("site-chat"),
            {"nome": "Visitante", "conteudo": "Preciso de uma lavagem"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["started"])

        conversation = Conversa.objects.get(canal=Conversa.Canal.SITE)
        self.assertIsNone(conversation.telefone)
        self.assertEqual(conversation.nome_site, "Visitante")
        self.assertEqual(conversation.mensagens.count(), 1)

        other_visitor = Client()
        private_response = other_visitor.get(reverse("site-chat"))
        self.assertFalse(private_response.json()["started"])
        self.assertEqual(private_response.json()["messages"], [])

        staff = get_user_model().objects.create_user(username="site-chat-staff", is_staff=True)
        staff_client = Client()
        staff_client.force_login(staff)
        inbox_response = staff_client.get(reverse("whatsapp-inbox-detail", args=[conversation.pk]))
        self.assertContains(inbox_response, "Visitante")
        self.assertContains(inbox_response, "Chat do site")

    @patch("chatbot.views.send_whatsapp_text")
    def test_staff_reply_to_site_chat_appears_in_visitor_widget_not_whatsapp(self, send_whatsapp_mock):
        visitor = Client()
        visitor.post(
            reverse("site-chat"),
            {"nome": "Cliente", "conteudo": "Oi"},
        )
        conversation = Conversa.objects.get(canal=Conversa.Canal.SITE)

        staff = get_user_model().objects.create_user(username="site-replier", is_staff=True)
        staff_client = Client()
        staff_client.force_login(staff)
        response = staff_client.post(
            reverse("whatsapp-reply", args=[conversation.pk]),
            {"conteudo": "Olá! Como podemos ajudar?"},
        )
        self.assertRedirects(response, reverse("whatsapp-inbox-detail", args=[conversation.pk]))
        send_whatsapp_mock.assert_not_called()

        messages = visitor.get(reverse("site-chat")).json()["messages"]
        self.assertEqual(messages[-1]["direction"], Mensagem.Direcao.SAIDA)
        self.assertEqual(messages[-1]["content"], "Olá! Como podemos ajudar?")

    def test_site_chat_rejects_empty_or_oversized_messages(self):
        response = self.client.post(reverse("site-chat"), {"nome": "Cliente", "conteudo": " "})
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            reverse("site-chat"),
            {"nome": "Cliente", "conteudo": "x" * 4097},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Conversa.objects.filter(canal=Conversa.Canal.SITE).exists())
