from django.contrib.auth.models import Group, Permission, User
from django.test import TestCase
from django.urls import reverse

from sales.models import Shop


class AccountAccessTest(TestCase):
    def test_registration_creates_shop_owner_without_elevated_permissions(self):
        password = "Example-test-password-928!"
        response = self.client.post(
            reverse("register"),
            {
                "username": "merchant",
                "email": "merchant@example.test",
                "password1": password,
                "password2": password,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="merchant")
        self.assertTrue(user.groups.filter(name="Shop Owner").exists())
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

        self.assertRedirects(
            self.client.post(reverse("login"), {"username": user.username, "password": password}),
            reverse("dashboard"),
        )
        self.assertContains(self.client.get(reverse("dashboard")), "Shop Owner")
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        self.assertRedirects(
            self.client.get(reverse("dashboard")),
            f"{reverse('login')}?next={reverse('dashboard')}",
        )


class AccountAdminTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(username="admin")
        cls.owner = User.objects.create_user(username="owner")
        cls.staff = User.objects.create_user(username="staff", is_staff=True)
        cls.shop = Shop.objects.create(owner=cls.owner, name="Shop", address="Kathmandu")
        cls.group = Group.objects.create(name="Shop Owner")
        cls.staff.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="auth",
            content_type__model__in=["user", "group"],
        ))

    def test_delegated_staff_can_view_accounts_but_cannot_manage_privileges(self):
        self.client.force_login(self.staff)
        for model, obj in (("user", self.admin), ("group", self.group)):
            with self.subTest(model=model):
                self.assertEqual(self.client.get(reverse(f"admin:auth_{model}_changelist")).status_code, 200)
                self.assertEqual(self.client.post(reverse(f"admin:auth_{model}_add")).status_code, 403)
                for action in ("change", "delete"):
                    url = reverse(f"admin:auth_{model}_{action}", args=[obj.pk])
                    self.assertEqual(self.client.post(url).status_code, 403)

        password_url = reverse("admin:auth_user_password_change", args=[self.admin.pk])
        self.assertEqual(self.client.post(password_url).status_code, 403)

    def test_superuser_can_manage_accounts_but_cannot_delete_shop_owner(self):
        self.client.force_login(self.admin)
        for model in ("user", "group"):
            self.assertEqual(self.client.get(reverse(f"admin:auth_{model}_add")).status_code, 200)

        delete_url = reverse("admin:auth_user_delete", args=[self.owner.pk])
        self.assertEqual(self.client.post(delete_url, {"post": "yes"}).status_code, 403)
        users_url = reverse("admin:auth_user_changelist")
        self.client.post(users_url, {
            "action": "delete_selected",
            "_selected_action": [self.owner.pk, self.staff.pk],
            "post": "yes",
        })
        self.assertTrue(User.objects.filter(pk=self.staff.pk).exists())
        self.assertTrue(Shop.objects.filter(pk=self.shop.pk, owner=self.owner).exists())

        delete_staff = reverse("admin:auth_user_delete", args=[self.staff.pk])
        self.assertRedirects(self.client.post(delete_staff, {"post": "yes"}), users_url)
        self.assertFalse(User.objects.filter(pk=self.staff.pk).exists())
