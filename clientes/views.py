from django.contrib.auth.decorators import user_passes_test
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render

from agendamentos.models import Agendamento
from .models import Cliente


@user_passes_test(lambda user: user.is_staff)
def client_list(request):
    query = request.GET.get("q", "").strip()[:100]
    clients = Cliente.objects.annotate(total_agendamentos=Count("agendamentos")).order_by("nome")
    if query:
        clients = clients.filter(
            Q(nome__icontains=query) | Q(telefone__icontains=query) | Q(email__icontains=query)
        )
    return render(
        request,
        "clientes/lista.html",
        {"clientes": clients, "consulta": query},
    )


@user_passes_test(lambda user: user.is_staff)
def client_detail(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    agendamentos = Agendamento.objects.filter(cliente=cliente).select_related("servico").order_by("-inicio")
    return render(
        request,
        "clientes/detalhe.html",
        {"cliente": cliente, "agendamentos": agendamentos},
    )
