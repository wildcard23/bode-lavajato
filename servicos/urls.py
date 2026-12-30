from django.urls import path

from . import views

urlpatterns = [
    path("painel/precos/", views.price_management, name="service-price-management"),
]
