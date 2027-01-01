from django.contrib import messages
from django.contrib.auth import get_user_model, views as auth_views
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from chatbot.models import ConfiguracaoWhatsApp, public_whatsapp_phone
from relatorios.forms import ConfiguracaoSiteForm
from relatorios.models import ConfiguracaoSite
from .models import Funcionario
from .forms import FuncionarioCreationForm, NumeroWhatsAppPublicoForm, TeamMemberAccountForm


def team_login(request):
    has_superuser = get_user_model().objects.filter(is_superuser=True).exists()
    return auth_views.LoginView.as_view(
        template_name="registration/login.html",
        extra_context={"show_team_signup": not has_superuser},
    )(request)


@user_passes_test(lambda user: user.is_staff)
def account_settings(request):
    profile = Funcionario.objects.filter(usuario=request.user).first()
    public_phone = public_whatsapp_phone()
    site_config, _created = ConfiguracaoSite.objects.get_or_create(pk=1)
    contact_form = ConfiguracaoSiteForm(instance=site_config, prefix="site")
    if request.method == "POST":
        if "save_site_contact" in request.POST:
            contact_form = ConfiguracaoSiteForm(
                request.POST,
                instance=site_config,
                prefix="site",
            )
            if contact_form.is_valid():
                contact_form.save()
                messages.success(request, "Endereço e links públicos atualizados.")
                return redirect("account-settings")
        else:
            form = NumeroWhatsAppPublicoForm(request.POST)
            if form.is_valid():
                configuration, _created = ConfiguracaoWhatsApp.objects.get_or_create(pk=1)
                configuration.numero_publico = form.cleaned_data["numero"]
                configuration.save(update_fields=["numero_publico", "atualizado_em"])
                messages.success(request, "Número público do WhatsApp atualizado.")
                return redirect("account-settings")
    else:
        form = NumeroWhatsAppPublicoForm(initial={"numero": public_phone})
    if request.method == "POST" and "save_site_contact" in request.POST:
        form = NumeroWhatsAppPublicoForm(initial={"numero": public_phone})
    elif request.method == "POST":
        contact_form = ConfiguracaoSiteForm(instance=site_config, prefix="site")
    return render(
        request,
        "funcionarios/configuracoes.html",
        {
            "perfil": profile,
            "whatsapp_form": form,
            "whatsapp_number_configured": bool(public_phone),
            "site_contact_form": contact_form,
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
            "can_manage": request.user.is_superuser,
        },
    )


@user_passes_test(lambda user: user.is_staff)
@require_POST
def team_member_delete(request, pk):
    if not request.user.is_superuser:
        return HttpResponseForbidden()
    employee = get_object_or_404(
        Funcionario.objects.select_related("usuario"),
        usuario_id=pk,
    )
    user = employee.usuario
    if user.pk == request.user.pk:
        messages.error(request, "Você não pode excluir sua própria conta.")
        return redirect("team-management")
    username = user.get_username()
    with transaction.atomic():
        if user.is_superuser:
            superuser_ids = list(
                get_user_model().objects.select_for_update()
                .filter(is_superuser=True)
                .values_list("pk", flat=True)
            )
            if len(superuser_ids) <= 1:
                messages.error(request, "Não é possível excluir o último administrador.")
                return redirect("team-management")
        user.delete()
    messages.success(request, f"A conta de {username} foi excluída.")
    return redirect("team-management")


def team_member_create(request):
    user_model = get_user_model()
    has_superuser = user_model.objects.filter(is_superuser=True).exists()
    if not request.user.is_authenticated:
        if has_superuser:
            return redirect("login")
    elif not request.user.is_superuser:
        return HttpResponseForbidden()

    if request.method == "POST":
        form = TeamMemberAccountForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save(commit=False)
                user.is_staff = True
                user.is_active = True
                user.is_superuser = not has_superuser
                user.save()
                Funcionario.objects.create(usuario=user)
            messages.success(request, "Usuário da equipe criado com sucesso.")
            if not has_superuser:
                messages.success(request, "Conta administradora criada. Entre no painel com o usuário e senha cadastrados.")
                return redirect("login")
            return redirect("team-management")
    else:
        form = TeamMemberAccountForm()

    return render(request, "funcionarios/criar.html", {"form": form, "public_page": True})
