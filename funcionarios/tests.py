from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from chatbot.models import ConfiguracaoWhatsApp
from .models import Funcionario


class TeamAccountSettingsTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="equipe-settings",
            password="test-password",
            first_name="Equipe",
            is_staff=True,
        )
        Funcionario.objects.create(usuario=user, cargo="Atendimento")

    def test_staff_can_open_settings_and_logout(self):
        response = self.client.get(reverse("account-settings"))
        self.assertEqual(response.status_code, 302)

        self.client.login(username="equipe-settings", password="test-password")
        response = self.client.get(reverse("account-settings"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sair da conta da equipe")
        self.assertContains(response, "Atendimento")
        self.assertContains(response, "NuPay pendente")
        self.assertContains(response, "50% de sinal online")
        self.assertContains(response, "Não coloque chaves secretas neste painel.")
        self.assertContains(response, "Número público do WhatsApp")

        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("login"))

    def test_staff_can_save_public_whatsapp_number_for_the_site_chat(self):
        self.client.login(username="equipe-settings", password="test-password")
        response = self.client.post(
            reverse("account-settings"),
            {"numero": "(11) 99999-1212"},
        )
        self.assertRedirects(response, reverse("account-settings"))
        self.assertEqual(ConfiguracaoWhatsApp.objects.get(pk=1).numero_publico, "5511999991212")

        home = self.client.get(reverse("home"))
        self.assertContains(home, 'data-whatsapp-phone="5511999991212"')

    def test_staff_cannot_save_an_invalid_public_whatsapp_number(self):
        self.client.login(username="equipe-settings", password="test-password")
        response = self.client.post(reverse("account-settings"), {"numero": "123"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Informe o número com DDD e código do país.")
        self.assertFalse(ConfiguracaoWhatsApp.objects.exists())


class TeamManagementTests(TestCase):
    def test_public_signup_creates_first_superuser_account(self):
        response = self.client.post(
            reverse("team-member-create"),
            {
                "username": "administrador",
                "first_name": "Administrador",
                "password1": "Strong-test-password-2026!",
                "password2": "Strong-test-password-2026!",
            },
        )
        self.assertRedirects(response, reverse("login"))
        created_user = get_user_model().objects.get(username="administrador")
        self.assertTrue(created_user.is_staff)
        self.assertTrue(created_user.is_superuser)

    def test_public_signup_is_blocked_after_superuser_exists(self):
        get_user_model().objects.create_superuser(
            username="owner",
            email="owner@example.com",
            password="owner-test-password",
        )
        response = self.client.get(reverse("team-member-create"))
        self.assertRedirects(response, reverse("login"))

    def test_staff_can_view_team_but_cannot_create_accounts(self):
        staff = get_user_model().objects.create_user(
            username="team-reader",
            password="test-password",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.get(reverse("team-management"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Criar acesso")

        response = self.client.post(reverse("team-management"), {"username": "unauthorized"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(get_user_model().objects.filter(username="unauthorized").exists())

    def test_superuser_can_create_a_staff_user_and_employee_profile(self):
        owner = get_user_model().objects.create_superuser(
            username="owner",
            email="owner@example.com",
            password="owner-test-password",
        )
        self.client.force_login(owner)

        response = self.client.post(
            reverse("team-management"),
            {
                "first_name": "Mariana",
                "last_name": "Atendimento",
                "username": "mariana-equipe",
                "email": "mariana@example.com",
                "telefone": "(11) 99999-1212",
                "cargo": "Atendimento",
                "password1": "Strong-test-password-2026!",
                "password2": "Strong-test-password-2026!",
            },
        )
        self.assertRedirects(response, reverse("team-management"))
        created_user = get_user_model().objects.get(username="mariana-equipe")
        self.assertTrue(created_user.is_staff)
        self.assertFalse(created_user.is_superuser)
        self.assertTrue(created_user.check_password("Strong-test-password-2026!"))
        profile = Funcionario.objects.get(usuario=created_user)
        self.assertEqual(profile.cargo, "Atendimento")
        self.assertEqual(profile.telefone, "(11) 99999-1212")

    def test_superuser_can_delete_an_employee_account(self):
        owner = get_user_model().objects.create_superuser(
            username="owner",
            email="owner@example.com",
            password="owner-test-password",
        )
        employee = get_user_model().objects.create_user(
            username="employee",
            password="employee-test-password",
            is_staff=True,
        )
        profile = Funcionario.objects.create(usuario=employee)
        self.client.force_login(owner)

        response = self.client.post(reverse("team-member-delete", args=[employee.pk]))

        self.assertRedirects(response, reverse("team-management"))
        self.assertFalse(get_user_model().objects.filter(pk=employee.pk).exists())
        self.assertFalse(Funcionario.objects.filter(pk=profile.pk).exists())

    def test_regular_staff_cannot_delete_employee_accounts(self):
        staff = get_user_model().objects.create_user(
            username="team-reader",
            password="test-password",
            is_staff=True,
        )
        employee = get_user_model().objects.create_user(
            username="employee",
            password="employee-test-password",
            is_staff=True,
        )
        Funcionario.objects.create(usuario=employee)
        self.client.force_login(staff)

        response = self.client.post(reverse("team-member-delete", args=[employee.pk]))

        self.assertEqual(response.status_code, 403)
        self.assertTrue(get_user_model().objects.filter(pk=employee.pk).exists())

    def test_superuser_cannot_delete_own_account(self):
        owner = get_user_model().objects.create_superuser(
            username="owner",
            email="owner@example.com",
            password="owner-test-password",
        )
        Funcionario.objects.create(usuario=owner)
        self.client.force_login(owner)

        response = self.client.post(reverse("team-member-delete", args=[owner.pk]))

        self.assertRedirects(response, reverse("team-management"))
        self.assertTrue(get_user_model().objects.filter(pk=owner.pk).exists())
