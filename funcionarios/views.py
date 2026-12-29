from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render

from chatbot.models import ConfiguracaoWhatsApp, public_whatsapp_phone
from .models import Funcionario
from .forms import FuncionarioCreationForm, NumeroWhatsAppPublicoForm, TeamMemberAccountForm


@user_passes_test(lambda user: user.is_staff)
def account_settings(request):
    profile = Funcionario.objects.filter(usuario=request.user).first()
    public_phone = public_whatsapp_phone()
    if request.method == "POST":
        form = NumeroWhatsAppPublicoForm(request.POST)
        if form.is_valid():
            configuration, _created = ConfiguracaoWhatsApp.objects.get_or_create(pk=1)
            configuration.numero_publico = form.cleaned_data["numero"]
            configuration.save(update_fields=["numero_publico", "atualizado_em"])
            messages.success(request, "Número público do WhatsApp atualizado.")
            return redirect("account-settings")
    else:
        form = NumeroWhatsAppPublicoForm(initial={"numero": public_phone})
    return render(
        request,
        "funcionarios/configuracoes.html",
        {
            "perfil": profile,
            "whatsapp_form": form,
            "whatsapp_number_configured": bool(public_phone),
        },
    )


@user_passes_test(lambda user: user.is_staff)
def team_management(request):
    if request.method == "POST":
        if not request.user.is_superuser:
            return HttpResponseForbidden()
        form = FuncionarioCreationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save(commit=False)
                user.is_staff = True
                user.is_active = True
                user.save()
                Funcionario.objects.create(
                    usuario=user,
                    telefone=form.cleaned_data["telefone"],
                    cargo=form.cleaned_data["cargo"],
                )
            messages.success(request, "Funcionário cadastrado. Compartilhe o acesso de forma segura.")
            return redirect("team-management")
    else:
        form = FuncionarioCreationForm()

    employees = Funcionario.objects.select_related("usuario").order_by("usuario__first_name", "usuario__username")
    return render(
        request,
        "funcionarios/equipe.html",
        {
            "funcionarios": employees,
            "form": form,
            "can_create": request.user.is_superuser,
        },
    )


def team_member_create(request):
    if request.method == "POST":
        form = TeamMemberAccountForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save(commit=False)
                user.is_staff = True
                user.is_active = True
                user.save()
                Funcionario.objects.create(usuario=user)
            messages.success(request, "Usuário da equipe criado com sucesso.")
            return redirect("team-management")
    else:
        form = TeamMemberAccountForm()

    return render(request, "funcionarios/criar.html", {"form": form, "public_page": True})
