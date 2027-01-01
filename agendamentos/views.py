import logging
from datetime import datetime, time, timedelta
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from clientes.models import Cliente
from servicos.models import PrecoServico, Servico
from chatbot.models import public_whatsapp_phone
from chatbot.services import record_site_booking_inbox
from relatorios.models import ConfiguracaoSite
from .availability import available_slots
from .forms import BookingForm
from .models import Agendamento, ConfiguracaoPagamento, HorarioFuncionamento

logger = logging.getLogger(__name__)


def _public_footer_context():
    return {
        "site_config": ConfiguracaoSite.objects.filter(pk=1).first(),
        "horarios_funcionamento": HorarioFuncionamento.objects.all(),
    }


def _booking_price_map():
    result = {}
    for service_id, vehicle, price, duration, active in PrecoServico.objects.filter(servico__disponivel=True).values_list(
        "servico_id", "tipo_veiculo", "preco", "duracao_minutos", "ativo"
    ):
        if active and price > 0:
            result.setdefault(service_id, []).append((vehicle, price, duration))
    return result


def booking(request):
    if request.method == "POST":
        form = BookingForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            start = timezone.make_aware(datetime.combine(data["data"], time.fromisoformat(data["horario"])))
            end = start + timedelta(minutes=data["duracao_calculada"])
            try:
                with transaction.atomic():
                    HorarioFuncionamento.objects.select_for_update().filter(
                        dia_semana=data["data"].weekday(),
                        aberto=True,
                    ).first()
                    cliente, created = Cliente.objects.get_or_create(
                        telefone=data["telefone"],
                        defaults={"nome": data["nome"]},
                    )
                    if not created and cliente.nome != data["nome"]:
                        cliente.nome = data["nome"]
                        cliente.save(update_fields=["nome", "atualizado_em"])
                    appointment = Agendamento(
                        cliente=cliente,
                        servico=data["servico"],
                        inicio=start,
                        fim=end,
                        tipo_veiculo=data["tipo_veiculo"],
                        modelo_veiculo=data["modelo_veiculo"],
                        placa=data["placa"],
                        preco_cobrado=data["preco_calculado"],
                        forma_pagamento=data["forma_pagamento"],
                    )
                    appointment.full_clean()
                    appointment.save()
                    record_site_booking_inbox(request, appointment)
            except ValidationError as error:
                form.add_error(None, error)
            except IntegrityError:
                logger.exception("Falha ao salvar agendamento.")
                form.add_error(None, "Não foi possível confirmar esse horário. Atualize a página e tente novamente.")
            else:
                logger.info("Agendamento %s criado para cliente %s", appointment.pk, cliente.pk)
                whatsapp_phone = public_whatsapp_phone()
                whatsapp_message = (
                    f"Olá! Fiz um pedido de agendamento #{appointment.pk} no Lava-Jato do Bodinho.\n"
                    f"Cliente: {appointment.cliente.nome}\n"
                    f"WhatsApp: {appointment.cliente.telefone}\n"
                    f"Veículo: {appointment.get_tipo_veiculo_display()} {appointment.modelo_veiculo}\n"
                    f"Serviço: {appointment.servico.nome}\n"
                    f"Data e horário: {appointment.inicio:%d/%m/%Y às %H:%M}\n"
                    f"Valor previsto: R$ {appointment.preco_cobrado:.2f}."
                )
                return render(
                    request,
                    "agendamentos/confirmacao.html",
                    {
                        "agendamento": appointment,
                        "chave_pix": (
                            ConfiguracaoPagamento.objects.filter(pk=1).values_list("chave_pix", flat=True).first() or ""
                            if appointment.forma_pagamento.lower() == "pix"
                            else ""
                        ),
                        "whatsapp_public_phone": public_whatsapp_phone(),
                        "whatsapp_booking_link": (
                            f"https://wa.me/{whatsapp_phone}?text={quote(whatsapp_message)}"
                            if whatsapp_phone
                            else ""
                        ),
                        "public_page": True,
                        **_public_footer_context(),
                    },
                )
    else:
        form = BookingForm(initial={"tipo_veiculo": request.GET.get("tipo_veiculo", "")})
    return render(
        request,
        "agendamentos/booking.html",
        {
            "form": form,
            "precos_por_servico": {
                str(service_id): {
                    vehicle: {"preco": float(price), "duracao": duration}
                    for vehicle, price, duration in rows
                }
                for service_id, rows in _booking_price_map().items()
            },
            "formas_pagamento": settings.PAYMENT_METHODS,
            "whatsapp_public_phone": public_whatsapp_phone(),
            "public_page": True,
            **_public_footer_context(),
        },
    )


@require_GET
def available_times(request):
    try:
        day = datetime.strptime(request.GET.get("data", ""), "%Y-%m-%d").date()
        service = Servico.objects.get(pk=request.GET.get("servico"), disponivel=True)
        vehicle_type = request.GET.get("tipo_veiculo")
        if vehicle_type:
            price = PrecoServico.objects.filter(
                servico=service,
                tipo_veiculo=vehicle_type,
                ativo=True,
                preco__gt=0,
            ).first()
            if not price:
                return JsonResponse({"error": "Este serviço não está disponível para o veículo escolhido."}, status=400)
    except (ValueError, TypeError, Servico.DoesNotExist):
        return JsonResponse({"error": "Informe um serviço e uma data válidos."}, status=400)
    if day < timezone.localdate():
        return JsonResponse({"error": "A data precisa ser hoje ou futura."}, status=400)
    return JsonResponse({
        "horarios": [
            slot.strftime("%H:%M")
            for slot in available_slots(day, service, vehicle_type)
        ]
    })


@user_passes_test(lambda user: user.is_staff)
def appointment_list(request):
    appointments = Agendamento.objects.select_related("cliente", "servico").order_by("inicio")
    return render(
        request,
        "agendamentos/lista.html",
        {
            "agendamentos": appointments,
            "titulo": "Agendamentos",
            "descricao": "Consulte e atualize os horários da equipe.",
            "empty_title": "Nenhum agendamento cadastrado.",
            "empty_description": "As reservas recebidas aparecerão nesta lista.",
        },
    )


@user_passes_test(lambda user: user.is_staff)
def pending_orders(request):
    orders = Agendamento.objects.filter(status=Agendamento.Status.PENDENTE).select_related(
        "cliente", "servico"
    ).order_by("inicio")
    return render(
        request,
        "agendamentos/lista.html",
        {
            "agendamentos": orders,
            "titulo": "Pedidos pendentes",
            "descricao": "Reservas aguardando confirmação da equipe.",
            "empty_title": "Nenhum pedido pendente.",
            "empty_description": "Novas reservas dos clientes aparecerão aqui.",
        },
    )


@user_passes_test(lambda user: user.is_staff)
@require_POST
def update_appointment_status(request, pk):
    appointment = get_object_or_404(Agendamento, pk=pk)
    new_status = request.POST.get("status")
    valid_statuses = {status for status, _label in Agendamento.Status.choices}
    if new_status not in valid_statuses:
        messages.error(request, "Status de agendamento inválido.")
    else:
        appointment.status = new_status
        try:
            appointment.full_clean()
            appointment.save(update_fields=["status"])
        except ValidationError as error:
            messages.error(request, "Não foi possível atualizar: " + "; ".join(error.messages))
        else:
            messages.success(request, "Status do agendamento atualizado.")
    return redirect("appointment-list")


@user_passes_test(lambda user: user.is_staff)
@require_POST
def update_deposit_status(request, pk):
    appointment = get_object_or_404(Agendamento, pk=pk)
    received = request.POST.get("recebido")
    destination = "pending-orders" if request.POST.get("origem") == "pending-orders" else "appointment-list"
    if received not in {"sim", "nao"}:
        messages.error(request, "Status do sinal inválido.")
    elif received == "sim" and appointment.status == Agendamento.Status.CANCELADO:
        messages.error(request, "Não é possível registrar sinal recebido em um agendamento cancelado.")
    elif received == "sim" and appointment.sinal_valor <= 0:
        messages.error(request, "Configure um preço maior que zero para registrar o recebimento do sinal.")
    else:
        appointment.sinal_recebido = received == "sim"
        appointment.save(update_fields=["sinal_recebido"])
        messages.success(request, "Recebimento do sinal atualizado.")
    return redirect(destination)
