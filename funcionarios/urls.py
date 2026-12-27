from django.urls import path

from . import views

urlpatterns = [
    path("painel/configuracoes/", views.account_settings, name="account-settings"),
    path("painel/funcionarios/", views.team_management, name="team-management"),
]
