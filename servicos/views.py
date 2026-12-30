from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction
from django.forms import modelformset_factory
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render

from .forms import PrecoServicoForm
from .models import PrecoServico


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
