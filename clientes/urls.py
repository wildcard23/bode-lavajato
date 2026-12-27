from django.urls import path

from . import views

urlpatterns = [
    path("painel/clientes/", views.client_list, name="client-list"),
    path("painel/clientes/<int:pk>/", views.client_detail, name="client-detail"),
]
