from django.urls import path

from . import views

urlpatterns = [
    path("agendar/", views.booking, name="booking"),
    path("api/horarios-disponiveis/", views.available_times, name="available-times"),
    path("painel/agendamentos/", views.appointment_list, name="appointment-list"),
    path("painel/pedidos/", views.pending_orders, name="pending-orders"),
    path("painel/agendamentos/<int:pk>/status/", views.update_appointment_status, name="appointment-status"),
    path("painel/agendamentos/<int:pk>/sinal/", views.update_deposit_status, name="deposit-status"),
]
