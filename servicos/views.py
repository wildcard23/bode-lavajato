from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction
from django.forms import modelformset_factory
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import PrecoServicoForm, ServicoForm
from .models import PrecoServico, Servico, TipoVeiculo


PrecoServicoFormSet = modelformset_factory(PrecoServico, form=PrecoServicoForm, extra=0)


@user_passes_test(lambda user: user.is_staff)
def price_management(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden()

    queryset = PrecoServico.objects.select_related("servico").order_by("servico__nome", "tipo_veiculo")
    formset = PrecoServicoFormSet(request.POST or None, queryset=queryset)
    if request.method == "POST" and formset.is_valid():
        with transaction.atomic():
            formset.save()
        messages.success(request, "Pre\u00e7os atualizados com sucesso.")
        return redirect("service-price-management")

    return render(request, "servicos/precos.html", {"formset": formset})


@user_passes_test(lambda user: user.is_staff)
def service_management(request):
    form = ServicoForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            service = form.save()
            for vehicle_type in TipoVeiculo.values:
                if vehicle_type == TipoVeiculo.MOTO:
                    normalized = service.nome.casefold()
                    if "lavagem simples" in normalized:
                        price, duration = "25.00", 30
                    elif "lavagem completa" in normalized:
                        price, duration = "40.00", 60
                    elif "higien" in normalized:
                        price, duration = "70.00", 60
                    else:
                        price, duration = service.preco, service.duracao_minutos
                else:
                    price, duration = service.preco, service.duracao_minutos
                PrecoServico.objects.update_or_create(
                    servico=service,
                    tipo_veiculo=vehicle_type,
                    defaults={
                        "preco": price,
                        "duracao_minutos": duration,
                        "ativo": True,
                    },
                )
            messages.success(request, "Serviço cadastrado com sucesso.")
            return redirect("service-management")
    services = Servico.objects.prefetch_related("precos_veiculo").order_by("nome")
    return render(
        request,
        "servicos/servicos.html",
        {
            "form": form,
            "services": services,
        },
    )


@user_passes_test(lambda user: user.is_staff)
def service_edit(request, pk):
    service = get_object_or_404(Servico, pk=pk)
    form = ServicoForm(request.POST or None, instance=service)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Serviço atualizado com sucesso.")
        return redirect("service-management")
    return render(
        request,
        "servicos/servico_editar.html",
        {"form": form, "service": service},
    )


@user_passes_test(lambda user: user.is_staff)
@require_POST
def service_toggle(request, pk):
    service = get_object_or_404(Servico, pk=pk)
    service.disponivel = not service.disponivel
    service.save(update_fields=["disponivel"])
    status = "ativado" if service.disponivel else "desativado"
    messages.success(request, f"Serviço {status} com sucesso.")
    return redirect("service-management")
