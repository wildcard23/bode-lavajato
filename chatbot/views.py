import hashlib
import hmac
import json
import logging
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.http import HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from .models import Conversa, Mensagem
from .services import WebhookPayloadError, WhatsAppAPIError, handle_webhook_payload, send_whatsapp_text

logger = logging.getLogger(__name__)
staff_required = user_passes_test(lambda user: user.is_staff)


@csrf_exempt
def whatsapp_webhook(request):
    if request.method == "POST":
        return _process_webhook_post(request)
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    if request.GET.get("hub.mode") == "subscribe" and settings.WHATSAPP_VERIFY_TOKEN:
        if hmac.compare_digest(request.GET.get("hub.verify_token", ""), settings.WHATSAPP_VERIFY_TOKEN):
            return HttpResponse(request.GET.get("hub.challenge", ""))
    return HttpResponse("Verificação do webhook inválida.", status=403)


def _process_webhook_post(request):
    signature = request.headers.get("X-Hub-Signature-256", "")
    expected = "sha256=" + hmac.new(
        settings.WHATSAPP_APP_SECRET.encode("utf-8"),
        request.body,
        hashlib.sha256,
    ).hexdigest()
    if not settings.WHATSAPP_APP_SECRET or not hmac.compare_digest(signature, expected):
        return HttpResponse("Assinatura do webhook inválida.", status=403)
    try:
        payload = json.loads(request.body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Payload JSON inválido."}, status=400)
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        return JsonResponse({"error": "Payload de webhook não reconhecido."}, status=400)
    try:
        handle_webhook_payload(payload)
    except WebhookPayloadError as error:
        return JsonResponse({"error": str(error)}, status=400)
    except WhatsAppAPIError as error:
        logger.error("Resposta automática não enviada: %s", error)
        return JsonResponse({"error": str(error)}, status=502)
    return JsonResponse({"status": "ok"})


@staff_required
def inbox(request, pk=None):
    conversations = Conversa.objects.select_related("cliente").prefetch_related("mensagens")
    selected = get_object_or_404(conversations, pk=pk) if pk else conversations.first()
    return render(request, "chatbot/inbox.html", {"conversas": conversations, "selecionada": selected})


def _site_conversation(request, create=False, name=""):
    raw_token = request.session.get("site_chat_token")
    try:
        token = uuid.UUID(raw_token) if raw_token else None
    except (ValueError, TypeError, AttributeError):
        token = None

    if token:
        conversation = Conversa.objects.filter(site_token=token, canal=Conversa.Canal.SITE).first()
        if conversation or not create:
            return conversation
    elif not create:
        return None

    token = uuid.uuid4()
    request.session["site_chat_token"] = str(token)
    conversation, _created = Conversa.objects.get_or_create(
        site_token=token,
        defaults={
            "canal": Conversa.Canal.SITE,
            "nome_site": name,
            "bot_ativo": False,
        },
    )
    return conversation


def _site_chat_messages(conversation):
    return [
        {
            "id": message.pk,
            "direction": message.direcao,
            "content": message.conteudo,
            "created_at": timezone.localtime(message.criada_em).strftime("%d/%m %H:%M"),
        }
        for message in conversation.mensagens.all()
    ]


@require_http_methods(["GET", "POST"])
def site_chat(request):
    conversation = _site_conversation(request)
    if request.method == "GET":
        return JsonResponse(
            {
                "started": conversation is not None,
                "conversation_id": conversation.pk if conversation else None,
                "messages": _site_chat_messages(conversation) if conversation else [],
            }
        )

    text = request.POST.get("conteudo", "").strip()
    name = request.POST.get("nome", "").strip()
    if not text or len(text) > 4096:
        return JsonResponse({"error": "A mensagem precisa ter entre 1 e 4096 caracteres."}, status=400)
    if conversation is None and (not name or len(name) > 120):
        return JsonResponse({"error": "Informe seu nome para iniciar a conversa."}, status=400)

    if conversation is None:
        conversation = _site_conversation(request, create=True, name=name)
    Mensagem.objects.create(
        conversa=conversation,
        direcao=Mensagem.Direcao.ENTRADA,
        conteudo=text,
    )
    conversation.save(update_fields=["atualizada_em"])
    return JsonResponse(
        {
            "started": True,
            "conversation_id": conversation.pk,
            "messages": _site_chat_messages(conversation),
        }
    )


@staff_required
@require_POST
def reply(request, pk):
    conversation = get_object_or_404(Conversa, pk=pk)
    text = request.POST.get("conteudo", "").strip()
    if not text or len(text) > 4096:
        messages.error(request, "A mensagem precisa ter entre 1 e 4096 caracteres.")
        return redirect("whatsapp-inbox-detail", pk=pk)
    if conversation.canal == Conversa.Canal.SITE:
        Mensagem.objects.create(
            conversa=conversation,
            direcao=Mensagem.Direcao.SAIDA,
            conteudo=text,
        )
        conversation.save(update_fields=["atualizada_em"])
        messages.success(request, "Resposta enviada pelo chat do site.")
    else:
        try:
            send_whatsapp_text(conversation, text)
        except WhatsAppAPIError as error:
            messages.error(request, str(error))
        else:
            conversation.bot_ativo = False
            conversation.save(update_fields=["bot_ativo", "atualizada_em"])
            messages.success(request, "Resposta enviada pelo WhatsApp.")
    return redirect("whatsapp-inbox-detail", pk=pk)


@staff_required
@require_POST
def resume_bot(request, pk):
    conversation = get_object_or_404(Conversa, pk=pk)
    if conversation.canal != Conversa.Canal.WHATSAPP:
        messages.error(request, "O atendimento automático só pode ser retomado nas conversas do WhatsApp.")
        return redirect("whatsapp-inbox-detail", pk=pk)
    conversation.bot_ativo = True
    conversation.estado = {}
    conversation.save(update_fields=["bot_ativo", "estado", "atualizada_em"])
    messages.success(request, "Atendimento automático retomado.")
    return redirect("whatsapp-inbox-detail", pk=pk)
