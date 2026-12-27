from django.urls import path

from . import views

urlpatterns = [
    path("webhooks/whatsapp/", views.whatsapp_webhook, name="whatsapp-webhook"),
    path("webhooks/whatsapp/eventos/", views.whatsapp_webhook, name="whatsapp-webhook-events"),
    path("chat/site/", views.site_chat, name="site-chat"),
    path("painel/whatsapp/", views.inbox, name="whatsapp-inbox"),
    path("painel/whatsapp/<int:pk>/", views.inbox, name="whatsapp-inbox-detail"),
    path("painel/whatsapp/<int:pk>/responder/", views.reply, name="whatsapp-reply"),
    path("painel/whatsapp/<int:pk>/retomar/", views.resume_bot, name="whatsapp-resume"),
]
