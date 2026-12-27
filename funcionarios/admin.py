from django.contrib import admin
from .models import Funcionario


@admin.register(Funcionario)
class FuncionarioAdmin(admin.ModelAdmin):
    list_display = ("usuario", "cargo", "telefone", "ativo")
    list_filter = ("ativo", "cargo")
    search_fields = ("usuario__username", "usuario__first_name", "usuario__last_name", "telefone")
