from datetime import datetime, timedelta

from django.utils import timezone

from .models import Agendamento, HorarioFuncionamento


def available_slots(day, service, vehicle_type=None, exclude_appointment_id=None):
    hours = HorarioFuncionamento.objects.filter(dia_semana=day.weekday(), aberto=True).first()
    if not hours:
        return []

    opening = timezone.make_aware(datetime.combine(day, hours.abre))
    closing = timezone.make_aware(datetime.combine(day, hours.fecha))
    duration_minutes = service.duracao_minutos
    if vehicle_type:
        configured = service.precos_veiculo.filter(
            tipo_veiculo=vehicle_type,
            ativo=True,
        ).values_list("duracao_minutos", flat=True).first()
        if configured:
            duration_minutes = configured
    duration = timedelta(minutes=duration_minutes)
    step = timedelta(minutes=30)
    now = timezone.now()
    existing = Agendamento.objects.filter(inicio__lt=closing, fim__gt=opening).exclude(
        status=Agendamento.Status.CANCELADO
    )
    if exclude_appointment_id:
        existing = existing.exclude(pk=exclude_appointment_id)
    occupied = list(existing.values_list("inicio", "fim"))
    slots = []
    start = opening
    while start + duration <= closing:
        end = start + duration
        if start > now and not any(existing_start < end and existing_end > start for existing_start, existing_end in occupied):
            slots.append(start)
        start += step
    return slots
