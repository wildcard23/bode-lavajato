from django.urls import path

from . import views

urlpatterns = [
    path("painel/servicos/", views.service_management, name="service-management"),
    path("painel/servicos/<int:pk>/editar/", views.service_edit, name="service-edit"),
    path("painel/servicos/<int:pk>/status/", views.service_toggle, name="service-toggle"),
    path("painel/precos/", views.price_management, name="service-price-management"),
]
