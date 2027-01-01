from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.decorators import user_passes_test
from django.contrib import messages
from django.db.models import Count, Sum
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from agendamentos.models import Agendamento, ConfiguracaoPagamento, HorarioFuncionamento
from chatbot.models import Conversa, public_whatsapp_phone
from clientes.models import Cliente
from servicos.models import Servico
from .forms import ChavePixForm
from .models import ConfiguracaoSite, GaleriaAntesDepois


def home(request):
    site_config = ConfiguracaoSite.objects.filter(pk=1).first()
    return render(
        request,
        "home.html",
        {
            "servicos": Servico.objects.filter(disponivel=True).prefetch_related("precos_veiculo"),
            "galeria": GaleriaAntesDepois.objects.filter(ativo=True),
            "site_config": site_config,
            "horarios_funcionamento": HorarioFuncionamento.objects.all(),
            "formas_pagamento": settings.PAYMENT_METHODS,
            "whatsapp_public_phone": public_whatsapp_phone(),
            "public_page": True,
        },
    )


@user_passes_test(lambda user: user.is_staff)
def dashboard(request):
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today, time.min))
    end = start + timedelta(days=1)
    appointments = Agendamento.objects.select_related("cliente", "servico")
    today_appointments = appointments.filter(inicio__gte=start, inicio__lt=end)
    completed = appointments.filter(status=Agendamento.Status.CONCLUIDO)
    revenue = completed.aggregate(total=Sum("preco_cobrado"))["total"] or Decimal("0.00")
    return render(
        request,
        "relatorios/dashboard.html",
        {
            "clientes_total": Cliente.objects.count(),
            "agendamentos_hoje": today_appointments.count(),
            "pendentes": appointments.filter(status=Agendamento.Status.PENDENTE).count(),
            "servicos_realizados": completed.count(),
            "faturamento": revenue,
            "proximos": appointments.exclude(status=Agendamento.Status.CANCELADO).filter(inicio__gte=timezone.now())[:8],
            "conversas_abertas": Conversa.objects.filter(bot_ativo=False).count(),
            "servicos": Servico.objects.filter(disponivel=True).prefetch_related("precos_veiculo"),
        },
    )


@user_passes_test(lambda user: user.is_staff)
def report(request):
    completed = Agendamento.objects.filter(status=Agendamento.Status.CONCLUIDO)
    payment_settings = ConfiguracaoPagamento.objects.filter(pk=1).first()
    service_summary = completed.values("servico__nome").annotate(
        quantidade=Count("id"),
        faturamento=Sum("preco_cobrado"),
    ).order_by("-faturamento", "servico__nome")
    vehicle_summary = completed.values("tipo_veiculo").annotate(
        quantidade=Count("id"),
        faturamento=Sum("preco_cobrado"),
    ).order_by("tipo_veiculo")
    return render(
        request,
        "relatorios/relatorio.html",
        {
            "resumo_servicos": service_summary,
            "resumo_veiculos": vehicle_summary,
            "concluidos": completed.count(),
            "faturamento_total": completed.aggregate(total=Sum("preco_cobrado"))["total"] or Decimal("0.00"),
            "historico": completed.select_related("cliente", "servico").order_by("-inicio")[:25],
            "pix_form": ChavePixForm(initial={"chave_pix": payment_settings.chave_pix if payment_settings else ""}),
        },
    )


@user_passes_test(lambda user: user.is_staff)
@require_POST
def save_pix_key(request):
    form = ChavePixForm(request.POST)
    if not form.is_valid():
        errors = "; ".join(error for field_errors in form.errors.values() for error in field_errors)
        messages.error(request, "Não foi possível salvar a chave Pix: " + errors)
        return redirect("billing")

    payment_settings, _created = ConfiguracaoPagamento.objects.get_or_create(pk=1)
    payment_settings.chave_pix = form.cleaned_data["chave_pix"].strip()
    payment_settings.save(update_fields=["chave_pix", "atualizado_em"])
    if payment_settings.chave_pix:
        messages.success(request, "Chave Pix salva. Ela será exibida aos clientes que escolherem Pix.")
    else:
        messages.success(request, "Chave Pix removida.")
    return redirect("billing")
