from datetime import datetime, timedelta

from django.utils import timezone

from .models import Agendamento, HorarioFuncionamento


def available_slots(day, service, exclude_appointment_id=None):
    hours = HorarioFuncionamento.objects.filter(dia_semana=day.weekday(), aberto=True).first()
    if not hours:
        return []

    opening = timezone.make_aware(datetime.combine(day, hours.abre))
    closing = timezone.make_aware(datetime.combine(day, hours.fecha))
    duration = timedelta(minutes=service.duracao_minutos)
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
