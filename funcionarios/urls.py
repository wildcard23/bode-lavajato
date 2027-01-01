from django.urls import path

from . import views

urlpatterns = [
    path("painel/configuracoes/", views.account_settings, name="account-settings"),
    path("painel/funcionarios/", views.team_management, name="team-management"),
    path("painel/funcionarios/<int:pk>/excluir/", views.team_member_delete, name="team-member-delete"),
    path("painel/funcionarios/novo/", views.team_member_create, name="team-member-create"),
]
