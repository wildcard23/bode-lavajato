import json
import logging
import re
import smtplib
import urllib.error
import urllib.request
import uuid
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from agendamentos.availability import available_slots
from agendamentos.models import Agendamento, HorarioFuncionamento
from clientes.models import Cliente
from funcionarios.models import Funcionario
from servicos.models import PrecoServico, Servico, TipoVeiculo
from .models import Conversa, Mensagem

logger = logging.getLogger(__name__)


def get_site_conversation(request, create=False, name="", customer=None):
    raw_token = request.session.get("site_chat_token")
    try:
        token = uuid.UUID(raw_token) if raw_token else None
    except (ValueError, TypeError, AttributeError):
        token = None

    if token:
        conversation = Conversa.objects.filter(site_token=token, canal=Conversa.Canal.SITE).first()
        if conversation or not create:
            return conversation
    elif not create:
        return None

    token = uuid.uuid4()
    request.session["site_chat_token"] = str(token)
    conversation, _created = Conversa.objects.get_or_create(
        site_token=token,
        defaults={
            "canal": Conversa.Canal.SITE,
            "nome_site": name,
            "cliente": customer,
            "bot_ativo": False,
        },
    )
    return conversation


def record_site_booking_inbox(request, appointment):
    conversation = get_site_conversation(
        request,
        create=True,
        name=appointment.cliente.nome,
        customer=appointment.cliente,
    )
    updates = []
    if not conversation.cliente_id:
        conversation.cliente = appointment.cliente
        updates.append("cliente")
    if not conversation.nome_site:
        conversation.nome_site = appointment.cliente.nome
        updates.append("nome_site")
    if updates:
        conversation.save(update_fields=[*updates, "atualizada_em"])

    vehicle = f"{appointment.get_tipo_veiculo_display()} {appointment.modelo_veiculo}".strip()
    content = (
        f"Novo agendamento pelo site #{appointment.pk}\n"
        f"Cliente: {appointment.cliente.nome}\n"
        f"WhatsApp: {appointment.cliente.telefone}\n"
        f"Veículo: {vehicle}\n"
        f"Serviço: {appointment.servico.nome}\n"
        f"Data e horário: {appointment.inicio:%d/%m/%Y às %H:%M}\n"
        f"Valor previsto: R$ {appointment.preco_cobrado:.2f}\n"
        f"Status: {appointment.get_status_display()}."
    )
    Mensagem.objects.create(
        conversa=conversation,
        direcao=Mensagem.Direcao.ENTRADA,
        conteudo=content,
    )
    conversation.save(update_fields=["atualizada_em"])
    return conversation


MENU = (
    "Olá! Seja bem-vindo ao Lava-Jato do Bodinho! 🚗💦\n\n"
    "Como podemos ajudar?\n\n"
    "1. Lavagem simples.\n"
    "2. Lavagem completa.\n"
    "3. Higienização.\n"
    "4. Consultar preços.\n"
    "5. Agendar lavagem.\n"
    "6. Consultar agendamento.\n"
    "7. Falar com atendente."
)


class WhatsAppAPIError(Exception):
    pass


class WebhookPayloadError(Exception):
    pass


def send_whatsapp_text(conversation, text, message=None):
    if message is None:
        message = Mensagem.objects.create(
            conversa=conversation,
            direcao=Mensagem.Direcao.SAIDA,
            conteudo=text,
            entrega="pendente",
        )
    message.entrega = "pendente"
    message.save(update_fields=["entrega"])
    last_customer_message = conversation.mensagens.filter(direcao=Mensagem.Direcao.ENTRADA).order_by("-criada_em").first()
    if not last_customer_message or last_customer_message.criada_em < timezone.now() - timedelta(hours=24):
        message.entrega = "falhou"
        message.save(update_fields=["entrega"])
        raise WhatsAppAPIError(
            "A janela de atendimento de 24 horas expirou. Envie um modelo de mensagem aprovado pela Meta."
        )
    if not settings.WHATSAPP_ACCESS_TOKEN or not settings.WHATSAPP_PHONE_NUMBER_ID:
        message.entrega = "falhou"
        message.save(update_fields=["entrega"])
        raise WhatsAppAPIError("Configure WHATSAPP_ACCESS_TOKEN e WHATSAPP_PHONE_NUMBER_ID para enviar mensagens.")
    url = (
        f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/"
        f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    payload = json.dumps(
        {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": conversation.telefone.lstrip("+"),
            "type": "text",
            "text": {"preview_url": False, "body": text[:4096]},
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        message.entrega = "falhou"
        message.save(update_fields=["entrega"])
        logger.error("WhatsApp Graph API retornou HTTP %s.", error.code)
        raise WhatsAppAPIError(f"A API do WhatsApp recusou o envio (HTTP {error.code}).") from error
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        message.entrega = "falhou"
        message.save(update_fields=["entrega"])
        logger.error("Falha de comunicação com a API do WhatsApp: %s", type(error).__name__)
        raise WhatsAppAPIError("Não foi possível conectar à API do WhatsApp.") from error
    sent = result.get("messages", [])
    if not sent or not sent[0].get("id"):
        message.entrega = "falhou"
        message.save(update_fields=["entrega"])
        logger.error("Resposta da API do WhatsApp sem identificador de mensagem.")
        raise WhatsAppAPIError("A API não confirmou o envio da mensagem.")
    message.id_whatsapp = sent[0]["id"]
    message.entrega = "enviada"
    message.save(update_fields=["id_whatsapp", "entrega"])
    return message


def retry_failed_replies(conversation):
    for message in conversation.mensagens.filter(direcao=Mensagem.Direcao.SAIDA, entrega="falhou"):
        send_whatsapp_text(conversation, message.conteudo, message=message)


def _price_text():
    services = list(Servico.objects.filter(disponivel=True).order_by("nome"))
    if not services:
        return "No momento, não há serviços disponíveis. Fale com um atendente pelo número 7."
    lines = ["Nossos serviços e preços:"]
    for service in services:
        price = f"a partir de R$ {service.preco_minimo:.2f}" if service.preco_minimo is not None else "preço a definir"
        lines.append(f"• {service.nome}: {price} ({service.duracao_minutos} min)")
    return "\n".join(lines)


def _choose_service(number, vehicle_type=None):
    services = _menu_services()[:9]
    if vehicle_type:
        services = [
            service for service in services
            if service.precos_veiculo.filter(tipo_veiculo=vehicle_type, ativo=True, preco__gt=0).exists()
        ]
    if not services:
        return None, "No momento, não há serviços disponíveis para agendamento."
    listing = "\n".join(f"{index}. {service.nome}" for index, service in enumerate(services, 1))
    return services, f"Qual serviço você deseja?\n{listing}"


def _menu_services():
    preferred_order = {"Lavagem simples": 0, "Lavagem completa": 1, "Higienização": 2}
    return sorted(
        Servico.objects.filter(disponivel=True),
        key=lambda service: (preferred_order.get(service.nome, 3), service.nome.casefold()),
    )


def _notify_staff(conversation):
    emails = list(
        Funcionario.objects.filter(ativo=True, usuario__is_active=True)
        .exclude(usuario__email="")
        .values_list("usuario__email", flat=True)
    )
    if emails:
        try:
            send_mail(
                "Cliente solicitou atendimento humano",
                f"A conversa do WhatsApp {conversation.telefone} precisa de atendimento. "
                "Acesse o painel para responder.",
                settings.DEFAULT_FROM_EMAIL,
                emails,
                fail_silently=False,
            )
        except (smtplib.SMTPException, OSError):
            logger.exception("Falha ao enviar email de alerta da conversa %s.", conversation.pk)
    else:
        logger.warning("Sem funcionários ativos com email para notificar sobre a conversa %s.", conversation.pk)


def _upcoming_customer_appointments(conversation):
    customer = Cliente.objects.filter(telefone=conversation.telefone).first()
    if not customer:
        return []
    return list(
        Agendamento.objects.filter(
            cliente=customer,
            inicio__gte=timezone.now(),
            status__in=[Agendamento.Status.PENDENTE, Agendamento.Status.CONFIRMADO],
        ).select_related("servico").order_by("inicio")[:10]
    )


def _appointment_options(appointments):
    return "\n".join(
        f"{index}. #{appointment.pk} {appointment.servico.nome} — {appointment.inicio:%d/%m/%Y às %H:%M}"
        for index, appointment in enumerate(appointments, 1)
    )


def process_inbound(conversation, text):
    normalized = text.strip().lower()
    if not conversation.bot_ativo:
        return None

    if normalized in {"menu", "oi", "olá", "ola", "início", "inicio"}:
        conversation.estado = {}
        conversation.save(update_fields=["estado", "atualizada_em"])
        return MENU

    if normalized in {"7", "atendente", "humano", "falar com atendente"}:
        conversation.bot_ativo = False
        conversation.estado = {}
        conversation.save(update_fields=["bot_ativo", "estado", "atualizada_em"])
        _notify_staff(conversation)
        return "Certo! Avisei nossa equipe. Um atendente vai falar com você em breve."

    if normalized in {"cancelar", "remarcar"}:
        upcoming = _upcoming_customer_appointments(conversation)
        if not upcoming:
            return "Não encontrei agendamentos futuros para alterar neste número. Digite 5 para agendar."
        flow = "cancel" if normalized == "cancelar" else "reschedule"
        conversation.estado = {
            "flow": flow,
            "step": "choose",
            "appointment_ids": [appointment.pk for appointment in upcoming],
        }
        conversation.save(update_fields=["estado", "atualizada_em"])
        action = "cancelar" if flow == "cancel" else "remarcar"
        return f"Qual agendamento você deseja {action}?\n{_appointment_options(upcoming)}\nEnvie o número da lista."

    state = conversation.estado or {}
    if state.get("flow") == "cancel":
        if state.get("step") == "choose":
            try:
                index = int(normalized) - 1
                appointment_id = state["appointment_ids"][index]
                appointment = Agendamento.objects.get(
                    pk=appointment_id,
                    cliente__telefone=conversation.telefone,
                    status__in=[Agendamento.Status.PENDENTE, Agendamento.Status.CONFIRMADO],
                )
            except (ValueError, IndexError, KeyError, Agendamento.DoesNotExist):
                return "Escolha o número de um dos agendamentos listados."
            state.update(step="confirm", appointment_id=appointment.pk)
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return f"Confirma cancelar {appointment.servico.nome} em {appointment.inicio:%d/%m/%Y às %H:%M}? Responda SIM ou NÃO."
        if state.get("step") == "confirm":
            if normalized in {"não", "nao", "n"}:
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Tudo certo, o agendamento continua ativo. Digite MENU para voltar."
            if normalized not in {"sim", "s", "1"}:
                return "Responda SIM para cancelar ou NÃO para manter o horário."
            appointment = Agendamento.objects.filter(
                pk=state.get("appointment_id"),
                cliente__telefone=conversation.telefone,
                status__in=[Agendamento.Status.PENDENTE, Agendamento.Status.CONFIRMADO],
            ).first()
            if not appointment:
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Esse agendamento não está mais ativo. Digite 6 para consultar seus horários."
            appointment.status = Agendamento.Status.CANCELADO
            appointment.save(update_fields=["status"])
            conversation.estado = {}
            conversation.save(update_fields=["estado", "atualizada_em"])
            return f"Agendamento #{appointment.pk} cancelado. Se precisar, digite 5 para reservar outro horário."
    if state.get("flow") == "reschedule":
        if state.get("step") == "choose":
            try:
                index = int(normalized) - 1
                appointment_id = state["appointment_ids"][index]
                appointment = Agendamento.objects.get(
                    pk=appointment_id,
                    cliente__telefone=conversation.telefone,
                    status__in=[Agendamento.Status.PENDENTE, Agendamento.Status.CONFIRMADO],
                )
            except (ValueError, IndexError, KeyError, Agendamento.DoesNotExist):
                return "Escolha o número de um dos agendamentos listados."
            state.update(step="date", appointment_id=appointment.pk)
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return f"Qual a nova data para {appointment.servico.nome}? Envie no formato DD/MM/AAAA."
        if state.get("step") == "date":
            try:
                day = datetime.strptime(text.strip(), "%d/%m/%Y").date()
                appointment = Agendamento.objects.get(
                    pk=state["appointment_id"],
                    cliente__telefone=conversation.telefone,
                    status__in=[Agendamento.Status.PENDENTE, Agendamento.Status.CONFIRMADO],
                )
            except ValueError:
                return "Data inválida. Envie no formato DD/MM/AAAA."
            except (KeyError, Agendamento.DoesNotExist):
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Esse agendamento não está mais ativo. Digite 6 para consultar seus horários."
            if day < timezone.localdate():
                return "A data precisa ser hoje ou futura. Envie outra data (DD/MM/AAAA)."
            slots = available_slots(day, appointment.servico, exclude_appointment_id=appointment.pk)
            if not slots:
                return "Não há horários disponíveis nessa data. Envie outra data (DD/MM/AAAA)."
            state.update(step="time", date=day.isoformat(), times=[slot.strftime("%H:%M") for slot in slots])
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return "Novos horários disponíveis: " + ", ".join(state["times"]) + ". Envie o horário escolhido (HH:MM)."
        if state.get("step") == "time":
            selected = text.strip()
            if selected not in state.get("times", []):
                return "Escolha um dos horários disponíveis no formato HH:MM."
            state.update(step="confirm", time=selected)
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return f"Confirma a remarcação para {datetime.fromisoformat(state['date']):%d/%m/%Y} às {selected}? Responda SIM ou NÃO."
        if state.get("step") == "confirm":
            if normalized in {"não", "nao", "n"}:
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Remarcação cancelada; seu horário anterior continua ativo. Digite MENU para voltar."
            if normalized not in {"sim", "s", "1"}:
                return "Responda SIM para confirmar ou NÃO para manter o horário anterior."
            try:
                with transaction.atomic():
                    appointment = Agendamento.objects.select_for_update().get(
                        pk=state["appointment_id"],
                        cliente__telefone=conversation.telefone,
                        status__in=[Agendamento.Status.PENDENTE, Agendamento.Status.CONFIRMADO],
                    )
                    new_start = timezone.make_aware(
                        datetime.combine(
                            datetime.fromisoformat(state["date"]).date(),
                            time.fromisoformat(state["time"]),
                        )
                    )
                    HorarioFuncionamento.objects.select_for_update().filter(
                        dia_semana=new_start.weekday(),
                        aberto=True,
                    ).first()
                    if new_start not in available_slots(
                        new_start.date(),
                        appointment.servico,
                        exclude_appointment_id=appointment.pk,
                    ):
                        state.update(step="date")
                        state.pop("time", None)
                        state.pop("times", None)
                        conversation.estado = state
                        conversation.save(update_fields=["estado", "atualizada_em"])
                        return "Esse horário acabou de ficar indisponível. Envie outra data (DD/MM/AAAA)."
                    appointment.inicio = new_start
                    appointment.fim = new_start + timedelta(minutes=appointment.servico.duracao_minutos)
                    appointment.full_clean()
                    appointment.save(update_fields=["inicio", "fim"])
                    conversation.estado = {}
                    conversation.save(update_fields=["estado", "atualizada_em"])
            except (KeyError, ValueError, Agendamento.DoesNotExist):
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Não consegui concluir a remarcação. Digite REMARCAR para tentar novamente."
            except ValidationError:
                state.update(step="date")
                state.pop("time", None)
                state.pop("times", None)
                conversation.estado = state
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Esse horário foi reservado enquanto você confirmava. Envie outra data (DD/MM/AAAA)."
            return f"Agendamento #{appointment.pk} remarcado para {appointment.inicio:%d/%m/%Y às %H:%M}."

    if state.get("flow") == "booking":
        step = state.get("step")
        if step == "name":
            name = text.strip()
            if not name or len(name) > 120:
                return "Não consegui validar esse nome. Envie seu nome completo (até 120 caracteres)."
            state.update(step="vehicle", name=name)
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return "Qual tipo de veículo?\n1. Hatch\n2. Sedan\n3. SUV\n4. Caminhonete\n5. Moto"
        if step == "vehicle":
            vehicle_types = [
                TipoVeiculo.HATCH,
                TipoVeiculo.SEDAN,
                TipoVeiculo.SUV,
                TipoVeiculo.CAMINHONETE,
                TipoVeiculo.MOTO,
            ]
            try:
                vehicle_type = vehicle_types[int(normalized) - 1]
            except (ValueError, IndexError):
                return "Escolha 1 Hatch, 2 Sedan, 3 SUV, 4 Caminhonete ou 5 Moto."
            state.update(step="service", tipo_veiculo=vehicle_type)
            services, prompt = _choose_service(text, vehicle_type)
            if services is None:
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return prompt
            state["service_ids"] = [service.pk for service in services]
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return prompt
        if step == "service":
            try:
                index = int(normalized) - 1
                service_id = state["service_ids"][index]
                service = Servico.objects.get(pk=service_id, disponivel=True)
            except (ValueError, IndexError, KeyError, Servico.DoesNotExist):
                return "Escolha o número de um dos serviços listados."
            vehicle_config = PrecoServico.objects.filter(
                servico=service,
                tipo_veiculo=state.get("tipo_veiculo"),
                ativo=True,
            ).first()
            if not vehicle_config or vehicle_config.preco <= 0:
                return "O preço deste serviço ainda não foi configurado para o veículo escolhido. Fale com a equipe."
            state.update(
                step="date",
                service_id=service.pk,
                preco=str(vehicle_config.preco),
                duracao=str(vehicle_config.duracao_minutos),
            )
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return f"Qual a data desejada? Envie no formato DD/MM/AAAA. Serviço: {service.nome}."
        if step == "vehicle":
            vehicle_types = [
                TipoVeiculo.HATCH,
                TipoVeiculo.SEDAN,
                TipoVeiculo.SUV,
                TipoVeiculo.CAMINHONETE,
                TipoVeiculo.MOTO,
            ]
            try:
                vehicle_type = vehicle_types[int(normalized) - 1]
                service = Servico.objects.get(pk=state["service_id"], disponivel=True)
                vehicle_config = PrecoServico.objects.get(
                    servico=service,
                    tipo_veiculo=vehicle_type,
                    ativo=True,
                )
                price = vehicle_config.preco
            except (ValueError, IndexError, KeyError, Servico.DoesNotExist, PrecoServico.DoesNotExist):
                return "Escolha 1 Hatch, 2 Sedan, 3 SUV, 4 Caminhonete ou 5 Moto."
            if price <= 0:
                return "O pre?o deste ve?culo ainda n?o foi configurado. Fale com a equipe."
            state.update(
                step="date",
                tipo_veiculo=vehicle_type,
                preco=str(price),
                duracao=str(vehicle_config.duracao_minutos),
            )
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return f"{service.nome} para {vehicle_type}: R$ {price:.2f}. Qual data deseja? Envie DD/MM/AAAA."
        if step == "date":
            try:
                day = datetime.strptime(text.strip(), "%d/%m/%Y").date()
            except ValueError:
                return "Data inválida. Envie no formato DD/MM/AAAA."
            if day < timezone.localdate():
                return "A data precisa ser hoje ou futura. Envie outra data (DD/MM/AAAA)."
            try:
                service = Servico.objects.get(pk=state["service_id"], disponivel=True)
            except (KeyError, Servico.DoesNotExist):
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Esse serviço não está mais disponível. Digite 5 para iniciar outro agendamento."
            vehicle_type = state.get("tipo_veiculo")
            slots = available_slots(day, service, vehicle_type)
            if not slots:
                return "Não há horários disponíveis nessa data. Envie outra data (DD/MM/AAAA)."
            state.update(step="time", date=day.isoformat(), times=[slot.strftime("%H:%M") for slot in slots])
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            return "Horários disponíveis: " + ", ".join(state["times"]) + ". Envie o horário escolhido (HH:MM)."
        if step == "time":
            selected = text.strip()
            if selected not in state.get("times", []):
                return "Escolha um dos horários disponíveis no formato HH:MM."
            state.update(step="confirm", time=selected)
            conversation.estado = state
            conversation.save(update_fields=["estado", "atualizada_em"])
            service = Servico.objects.filter(pk=state.get("service_id")).first()
            vehicle_type = state.get("tipo_veiculo")
            vehicle_label = dict(TipoVeiculo.choices).get(vehicle_type, "Veículo")
            return (
                f"Confirma o agendamento de {service.nome} para "
                f"{vehicle_label} em {datetime.fromisoformat(state['date']):%d/%m/%Y} às {selected}? "
                "Responda SIM ou NÃO."
            )
        if step == "confirm":
            if normalized in {"não", "nao", "n"}:
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Agendamento cancelado. Digite 5 para escolher outro horário ou MENU para voltar."
            if normalized not in {"sim", "s", "1"}:
                return "Responda SIM para confirmar ou NÃO para cancelar."
            try:
                service = Servico.objects.get(pk=state["service_id"], disponivel=True)
                day = datetime.fromisoformat(state["date"]).date()
                selected_time = time.fromisoformat(state["time"])
                start = timezone.make_aware(datetime.combine(day, selected_time))
                duration_minutes = int(state.get("duracao", service.duracao_minutos))
                with transaction.atomic():
                    HorarioFuncionamento.objects.select_for_update().filter(
                        dia_semana=day.weekday(),
                        aberto=True,
                    ).first()
                    if start not in available_slots(day, service, state.get("tipo_veiculo")):
                        state.update(step="date")
                        state.pop("time", None)
                        state.pop("times", None)
                        conversation.estado = state
                        conversation.save(update_fields=["estado", "atualizada_em"])
                        return "Esse horário acabou de ficar indisponível. Envie outra data (DD/MM/AAAA)."
                    customer, created = Cliente.objects.get_or_create(
                        telefone=conversation.telefone,
                        defaults={"nome": state["name"]},
                    )
                    if not created and customer.nome != state["name"]:
                        customer.nome = state["name"]
                        customer.save(update_fields=["nome", "atualizado_em"])
                    vehicle_price = PrecoServico.objects.get(
                        servico=service,
                        tipo_veiculo=state["tipo_veiculo"],
                    ).preco
                    appointment = Agendamento(
                        cliente=customer,
                        servico=service,
                        tipo_veiculo=state["tipo_veiculo"],
                        inicio=start,
                        fim=start + timedelta(minutes=duration_minutes),
                        preco_cobrado=vehicle_price,
                    )
                    appointment.full_clean()
                    appointment.save()
                    conversation.cliente = customer
                    conversation.estado = {}
                    conversation.save(update_fields=["cliente", "estado", "atualizada_em"])
            except (KeyError, ValueError, Servico.DoesNotExist, PrecoServico.DoesNotExist):
                conversation.estado = {}
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Não consegui concluir o agendamento. Digite 5 para tentar novamente."
            except ValidationError:
                state.update(step="date")
                state.pop("time", None)
                state.pop("times", None)
                conversation.estado = state
                conversation.save(update_fields=["estado", "atualizada_em"])
                return "Esse horário foi reservado enquanto você confirmava. Envie outra data (DD/MM/AAAA)."
            logger.info("Agendamento %s criado pelo WhatsApp", appointment.pk)
            vehicle_label = dict(TipoVeiculo.choices).get(appointment.tipo_veiculo, "Veículo")
            return (
                f"Agendamento confirmado! {service.nome} para {vehicle_label}, "
                f"{start:%d/%m/%Y às %H:%M}. Valor: R$ {vehicle_price:.2f}. "
                f"Protocolo: #{appointment.pk}."
            )
        conversation.estado = {}
        conversation.save(update_fields=["estado", "atualizada_em"])
        return MENU

    if normalized == "4":
        return _price_text() + "\n\nPara agendar, digite 5. Para voltar ao menu, digite MENU."
    if normalized in {"1", "2", "3"}:
        services = _menu_services()
        index = int(normalized) - 1
        if index >= len(services):
            return "Esse serviço não está disponível. Digite 4 para consultar opções ou MENU."
        service = services[index]
        price = f"a partir de R$ {service.preco_minimo:.2f}" if service.preco_minimo is not None else "preço a definir"
        return (
            f"{service.nome}: {service.descricao or 'Consulte nossa equipe para mais detalhes.'}\n"
            f"Preço: {price} • Duração estimada: {service.duracao_minutos} minutos.\n"
            "Para agendar, digite 5. Para voltar ao menu, digite MENU."
        )
    if normalized == "5":
        conversation.estado = {"flow": "booking", "step": "name"}
        conversation.save(update_fields=["estado", "atualizada_em"])
        return "Vamos agendar! Qual é o seu nome completo?"
    if normalized == "6":
        customer = Cliente.objects.filter(telefone=conversation.telefone).first()
        if not customer:
            return "Não encontrei agendamentos para este número. Digite 5 para agendar ou MENU."
        upcoming = Agendamento.objects.filter(
            cliente=customer,
            inicio__gte=timezone.now(),
        ).exclude(status=Agendamento.Status.CANCELADO).select_related("servico")[:5]
        if not upcoming:
            return "Você não tem agendamentos futuros. Digite 5 para agendar ou MENU."
        rows = [
            f"• {appointment.servico.nome} — {appointment.inicio:%d/%m/%Y às %H:%M} ({appointment.get_status_display()})"
            for appointment in upcoming
        ]
        return "Seus próximos agendamentos:\n" + "\n".join(rows) + "\nPara alterar um horário, envie CANCELAR ou REMARCAR."
    return MENU


def extract_text(message):
    if message.get("type") == "text":
        text = message.get("text", {})
        body = text.get("body", "") if isinstance(text, dict) else ""
        return body if isinstance(body, str) else ""
    interactive = message.get("interactive", {})
    if not isinstance(interactive, dict):
        return ""
    button_reply = interactive.get("button_reply", {})
    list_reply = interactive.get("list_reply", {})
    if not isinstance(button_reply, dict) or not isinstance(list_reply, dict):
        return ""
    title = button_reply.get("title") or list_reply.get("title") or ""
    return title if isinstance(title, str) else ""


def handle_webhook_payload(payload):
    entries = payload.get("entry", [])
    if not isinstance(entries, list):
        raise WebhookPayloadError("O campo entry precisa ser uma lista.")
    for entry in entries:
        if not isinstance(entry, dict):
            raise WebhookPayloadError("Entrada de webhook inválida.")
        changes = entry.get("changes", [])
        if not isinstance(changes, list):
            raise WebhookPayloadError("O campo changes precisa ser uma lista.")
        for change in changes:
            if not isinstance(change, dict) or not isinstance(change.get("value", {}), dict):
                raise WebhookPayloadError("Alteração do webhook inválida.")
            value = change.get("value", {})
            raw_contacts = value.get("contacts", [])
            raw_messages = value.get("messages", [])
            if not isinstance(raw_contacts, list) or not isinstance(raw_messages, list):
                raise WebhookPayloadError("Contatos e mensagens precisam ser listas.")
            contacts = {
                item.get("wa_id"): item.get("profile", {}).get("name", "")
                for item in raw_contacts
                if isinstance(item, dict) and isinstance(item.get("profile", {}), dict)
                and isinstance(item.get("profile", {}).get("name", ""), str)
            }
            for incoming in raw_messages:
                if not isinstance(incoming, dict):
                    raise WebhookPayloadError("Mensagem recebida inválida.")
                sender = incoming.get("from", "")
                if not isinstance(sender, str) or not re.fullmatch(r"\d{8,15}", sender):
                    raise WebhookPayloadError("Número de origem inválido.")
                text = extract_text(incoming).strip()
                if not text:
                    continue
                if len(text) > 4096:
                    raise WebhookPayloadError("O texto recebido excede o limite aceito.")
                phone = f"+{sender}"
                conversation, _created = Conversa.objects.get_or_create(telefone=phone)
                provider_id = incoming.get("id")
                if provider_id is not None and (
                    not isinstance(provider_id, str) or len(provider_id) > 128
                ):
                    raise WebhookPayloadError("Identificador de mensagem inválido.")
                if provider_id and Mensagem.objects.filter(id_whatsapp=provider_id).exists():
                    retry_failed_replies(conversation)
                    continue
                try:
                    Mensagem.objects.create(
                        conversa=conversation,
                        direcao=Mensagem.Direcao.ENTRADA,
                        conteudo=text,
                        id_whatsapp=provider_id,
                    )
                except IntegrityError:
                    retry_failed_replies(conversation)
                    continue
                conversation.save(update_fields=["atualizada_em"])
                if not conversation.cliente_id:
                    display_name = (contacts.get(sender) or "").strip()[:120] or "Contato WhatsApp"
                    customer, _created = Cliente.objects.get_or_create(
                        telefone=phone,
                        defaults={"nome": display_name},
                    )
                    conversation.cliente = customer
                    conversation.save(update_fields=["cliente", "atualizada_em"])
                reply = process_inbound(conversation, text)
                if reply:
                    send_whatsapp_text(conversation, reply)
