from datetime import datetime, time, timedelta
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from chatbot.models import Conversa, Mensagem
from clientes.models import Cliente
from servicos.models import PrecoServico, Servico
from .availability import available_slots
from .models import Agendamento, ConfiguracaoPagamento, HorarioFuncionamento


class BusinessHoursDefaultsTests(TestCase):
    def test_initial_hours_are_eight_to_noon_monday_through_saturday(self):
        hours = list(
            HorarioFuncionamento.objects.order_by("dia_semana").values_list(
                "abre", "fecha", "aberto"
            )
        )

        self.assertEqual(
            hours,
            [(time(8), time(12), True)] * 6 + [(time(8), time(12), False)],
        )


class AvailabilityTests(TestCase):
    def setUp(self):
        self.day = timezone.localdate() + timedelta(days=1)
        self.service = Servico.objects.create(
            nome="Teste de duração",
            preco="35.00",
            duracao_minutos=60,
        )
        PrecoServico.objects.create(servico=self.service, tipo_veiculo="hatch", preco="35.00")
        HorarioFuncionamento.objects.update_or_create(
            dia_semana=self.day.weekday(),
            defaults={"abre": time(8), "fecha": time(10), "aberto": True},
        )

    def test_available_slots_respect_service_duration_and_existing_bookings(self):
        slots = available_slots(self.day, self.service)
        self.assertEqual([slot.strftime("%H:%M") for slot in slots], ["08:00", "08:30", "09:00"])
        customer = Cliente.objects.create(nome="João", telefone="+5511999991111")
        Agendamento.objects.create(
            cliente=customer,
            servico=self.service,
            inicio=timezone.make_aware(datetime.combine(self.day, time(8))),
            fim=timezone.make_aware(datetime.combine(self.day, time(9))),
            preco_cobrado=self.service.preco,
        )
        self.assertEqual(
            [slot.strftime("%H:%M") for slot in available_slots(self.day, self.service)],
            ["09:00"],
        )

    def test_available_slots_use_moto_duration(self):
        PrecoServico.objects.create(
            servico=self.service,
            tipo_veiculo="moto",
            preco="25.00",
            duracao_minutos=30,
            ativo=True,
        )
        slots = available_slots(self.day, self.service, "moto")
        self.assertEqual(
            [slot.strftime("%H:%M") for slot in slots],
            ["08:00", "08:30", "09:00", "09:30"],
        )

    @override_settings(WHATSAPP_PUBLIC_PHONE="5584998371177")
    def test_motorcycle_booking_link_prefills_type_without_submitting_form(self):
        response = self.client.get(reverse("booking"), {"tipo_veiculo": "moto"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Modelo da moto")
        self.assertNotContains(response, "Este campo é obrigatório.")
        self.assertContains(response, 'data-whatsapp-phone="5584998371177"')
        self.assertEqual(response.context["form"]["tipo_veiculo"].value(), "moto")

    @override_settings(WHATSAPP_PUBLIC_PHONE="5584998371177")
    def test_booking_page_offers_site_and_whatsapp_options(self):
        response = self.client.get(reverse("booking"))

        self.assertContains(response, 'href="#booking-form"')
        self.assertContains(response, "Agendar pelo site")
        self.assertContains(response, "Agendar pelo WhatsApp")
        self.assertContains(response, "https://wa.me/5584998371177?text=")

    def test_model_rejects_overlapping_reservations(self):
        customer = Cliente.objects.create(nome="João", telefone="+5511999991111")
        start = timezone.make_aware(datetime.combine(self.day, time(8)))
        Agendamento.objects.create(
            cliente=customer,
            servico=self.service,
            inicio=start,
            fim=start + timedelta(hours=1),
            preco_cobrado=self.service.preco,
        )
        conflict = Agendamento(
            cliente=customer,
            servico=self.service,
            inicio=start + timedelta(minutes=30),
            fim=start + timedelta(minutes=90),
            preco_cobrado=self.service.preco,
        )
        with self.assertRaises(ValidationError):
            conflict.full_clean()

    def test_booking_page_rejects_a_slot_that_was_taken(self):
        url = reverse("booking")
        first = {
            "nome": "Ana",
            "telefone": "(11) 99999-2222",
            "servico": self.service.pk,
                "tipo_veiculo": "hatch",
                "placa": "ABC1D23",
            "data": self.day.isoformat(),
            "horario": "08:00",
            "forma_pagamento": "Pix",
        }
        response = self.client.post(url, first)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "agendamentos/confirmacao.html")
        self.assertContains(response, "Preferência registrada. Nenhum pagamento foi cobrado pelo site.")
        self.assertEqual(Agendamento.objects.get().forma_pagamento, "Pix")
        second = {**first, "nome": "Bia", "telefone": "(11) 99999-3333", "horario": "08:30"}
        response = self.client.post(url, second)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "agendamentos/booking.html")
        self.assertEqual(Agendamento.objects.count(), 1)

    def test_booking_rejects_a_payment_method_not_configured(self):
        response = self.client.post(
            reverse("booking"),
            {
                "nome": "Ana",
                "telefone": "(11) 99999-2222",
                "servico": self.service.pk,
                "tipo_veiculo": "hatch",
                "placa": "ABC1D23",
                "data": self.day.isoformat(),
                "horario": "08:00",
                "forma_pagamento": "Transferência",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "agendamentos/booking.html")
        self.assertEqual(Agendamento.objects.count(), 0)

    def test_pix_confirmation_shows_saved_key_and_half_price_signal(self):
        ConfiguracaoPagamento.objects.create(pk=1, chave_pix="pix@example.com")
        response = self.client.post(
            reverse("booking"),
            {
                "nome": "Ana",
                "telefone": "(11) 99999-2222",
                "servico": self.service.pk,
                "tipo_veiculo": "hatch",
                "placa": "ABC1D23",
                "data": self.day.isoformat(),
                "horario": "08:00",
                "forma_pagamento": "Pix",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "pix@example.com")
        self.assertContains(response, "Sinal do agendamento (50%): R$ 17,50")

    @override_settings(WHATSAPP_PUBLIC_PHONE="5511999999999")
    def test_booking_confirmation_offers_whatsapp_with_request_details(self):
        response = self.client.post(
            reverse("booking"),
            {
                "nome": "Ana",
                "telefone": "(11) 99999-2222",
                "servico": self.service.pk,
                "tipo_veiculo": "hatch",
                "modelo_veiculo": "Onix",
                "placa": "ABC1D23",
                "data": self.day.isoformat(),
                "horario": "08:00",
                "forma_pagamento": "Pix",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="https://wa.me/5511999999999?text=')
        self.assertContains(response, "Abrir conversa no WhatsApp")
        message = parse_qs(urlsplit(response.context["whatsapp_booking_link"]).query)["text"][0]
        self.assertIn("Cliente: Ana", message)
        self.assertIn("Veículo: Hatch Onix", message)
        self.assertIn("Serviço: Teste de duração", message)
        self.assertIn("Data e horário:", message)

    def test_successful_booking_is_added_to_the_site_inbox(self):
        response = self.client.post(
            reverse("booking"),
            {
                "nome": "Ana",
                "telefone": "(11) 99999-2222",
                "servico": self.service.pk,
                "tipo_veiculo": "hatch",
                "modelo_veiculo": "Onix",
                "placa": "ABC1D23",
                "data": self.day.isoformat(),
                "horario": "08:00",
                "forma_pagamento": "Pix",
            },
        )

        self.assertEqual(response.status_code, 200)
        appointment = Agendamento.objects.get()
        conversation = Conversa.objects.get(
            site_token=self.client.session["site_chat_token"],
            canal=Conversa.Canal.SITE,
        )
        self.assertEqual(conversation.cliente, appointment.cliente)
        message = conversation.mensagens.get()
        self.assertEqual(message.direcao, Mensagem.Direcao.ENTRADA)
        self.assertIn(f"Novo agendamento pelo site #{appointment.pk}", message.conteudo)
        self.assertIn("Veículo: Hatch Onix", message.conteudo)

        site_chat = self.client.get(reverse("site-chat"))
        self.assertIn(message.conteudo, [row["content"] for row in site_chat.json()["messages"]])

        staff = get_user_model().objects.create_user(username="booking-inbox-staff", is_staff=True)
        self.client.force_login(staff)
        inbox = self.client.get(reverse("whatsapp-inbox-detail", args=[conversation.pk]))
        self.assertContains(inbox, "Novo agendamento pelo site")
        self.assertContains(inbox, "Veículo: Hatch Onix")

    def test_pix_key_is_not_shown_when_client_selects_card(self):
        ConfiguracaoPagamento.objects.create(pk=1, chave_pix="pix@example.com")
        response = self.client.post(
            reverse("booking"),
            {
                "nome": "Ana",
                "telefone": "(11) 99999-2222",
                "servico": self.service.pk,
                "tipo_veiculo": "hatch",
                "placa": "ABC1D23",
                "data": self.day.isoformat(),
                "horario": "08:00",
                "forma_pagamento": "Cartão",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "pix@example.com")
        self.assertNotContains(response, "Sinal do agendamento (50%)")

    def test_staff_can_mark_deposit_as_received_for_an_appointment(self):
        customer = Cliente.objects.create(nome="Cliente Pix", telefone="+5511999991100")
        start = timezone.make_aware(datetime.combine(self.day, time(8)))
        appointment = Agendamento.objects.create(
            cliente=customer,
            servico=self.service,
            inicio=start,
            fim=start + timedelta(hours=1),
            preco_cobrado=self.service.preco,
            forma_pagamento="Pix",
        )
        staff = get_user_model().objects.create_user(username="equipe-pagamentos", is_staff=True)
        self.client.force_login(staff)

        response = self.client.post(
            reverse("deposit-status", args=[appointment.pk]),
            {"recebido": "sim", "origem": "appointment-list"},
        )
        self.assertRedirects(response, reverse("appointment-list"))
        appointment.refresh_from_db()
        self.assertTrue(appointment.sinal_recebido)

    def test_canceled_appointment_cannot_be_marked_as_paid(self):
        customer = Cliente.objects.create(nome="Cliente cancelado", telefone="+5511999991101")
        start = timezone.make_aware(datetime.combine(self.day, time(8)))
        appointment = Agendamento.objects.create(
            cliente=customer,
            servico=self.service,
            inicio=start,
            fim=start + timedelta(hours=1),
            status=Agendamento.Status.CANCELADO,
        )
        staff = get_user_model().objects.create_user(username="equipe-cancelados", is_staff=True)
        self.client.force_login(staff)

        response = self.client.post(
            reverse("deposit-status", args=[appointment.pk]),
            {"recebido": "sim", "origem": "appointment-list"},
        )
        self.assertRedirects(response, reverse("appointment-list"))
        appointment.refresh_from_db()
        self.assertFalse(appointment.sinal_recebido)

    def test_staff_cannot_mark_zero_value_signal_as_received(self):
        customer = Cliente.objects.create(nome="Cliente sem preço", telefone="+5511999991102")
        service_without_price = Servico.objects.create(nome="Sem preço", preco="0.00", duracao_minutos=60)
        start = timezone.make_aware(datetime.combine(self.day, time(8)))
        appointment = Agendamento.objects.create(
            cliente=customer,
            servico=service_without_price,
            inicio=start,
            fim=start + timedelta(hours=1),
            preco_cobrado="0.00",
        )
        staff = get_user_model().objects.create_user(username="equipe-sem-preco", is_staff=True)
        self.client.force_login(staff)

        response = self.client.post(
            reverse("deposit-status", args=[appointment.pk]),
            {"recebido": "sim", "origem": "appointment-list"},
        )
        self.assertRedirects(response, reverse("appointment-list"))
        appointment.refresh_from_db()
        self.assertFalse(appointment.sinal_recebido)

    def test_available_times_endpoint_rejects_past_dates(self):
        response = self.client.get(
            reverse("available-times"),
            {"servico": self.service.pk, "data": (timezone.localdate() - timedelta(days=1)).isoformat()},
        )
        self.assertEqual(response.status_code, 400)

    def test_available_times_endpoint_returns_only_open_slots(self):
        response = self.client.get(
            reverse("available-times"),
            {"servico": self.service.pk, "data": self.day.isoformat()},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["horarios"], ["08:00", "08:30", "09:00"])

    def test_staff_can_open_a_separate_list_of_pending_orders(self):
        response = self.client.get(reverse("pending-orders"))
        self.assertEqual(response.status_code, 302)

        pending_customer = Cliente.objects.create(nome="Pedido novo", telefone="+5511999991112")
        confirmed_customer = Cliente.objects.create(nome="Já confirmado", telefone="+5511999991113")
        start = timezone.make_aware(datetime.combine(self.day, time(8)))
        Agendamento.objects.create(
            cliente=pending_customer,
            servico=self.service,
            inicio=start,
            fim=start + timedelta(hours=1),
            forma_pagamento="Cartão",
            status=Agendamento.Status.PENDENTE,
        )
        Agendamento.objects.create(
            cliente=confirmed_customer,
            servico=self.service,
            inicio=start + timedelta(hours=2),
            fim=start + timedelta(hours=3),
            status=Agendamento.Status.CONFIRMADO,
        )
        user = get_user_model().objects.create_user(username="equipe", password="test-password", is_staff=True)
        self.client.force_login(user)

        response = self.client.get(reverse("pending-orders"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["agendamentos"].count(), 1)
        self.assertContains(response, "Pedido novo")
        self.assertContains(response, "Cartão")
        self.assertNotContains(response, "Já confirmado")
