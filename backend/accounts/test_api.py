import json

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase
from django.urls import reverse


class RegistrationAPITest(TestCase):

    def setUp(self):
        # Enable real CSRF validation during testing.
        self.client = Client(enforce_csrf_checks=True)

        response = self.client.get(reverse("api_csrf"))
        self.token = response.json()["csrfToken"]

        self.data = {
            "username": "testmerchant",
            "email": "merchant@example.test",
            "password1": "StrongPassword928!",
            "password2": "StrongPassword928!",
        }

    # Reuse the same registration request across tests.
    def register(self):
        return self.client.post(
            reverse("api_register"),
            data=json.dumps(self.data),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.token,
        )

    # Verify successful registration and safe permissions.
    def test_valid_registration(self):
        self.data["is_superuser"] = True
        self.data["is_staff"] = True

        response = self.register()
        self.assertEqual(response.status_code, 201)

        user = User.objects.get(username="testmerchant")

        self.assertTrue(user.groups.filter(name="Shop Owner").exists())
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertTrue(user.check_password(self.data["password1"]))

    # Prevent multiple accounts with the same username.
    def test_duplicate_username(self):
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.register().status_code, 400)

        self.assertEqual(User.objects.filter(username="testmerchant").count(), 1)

    # Reject mismatched passwords.
    def test_password_mismatch(self):
        self.data["password2"] = "DifferentPassword!"

        self.assertEqual(self.register().status_code, 400)
        self.assertFalse(User.objects.exists())

    # Reject requests without a CSRF token.
    def test_missing_csrf_token(self):
        response = self.client.post(
            reverse("api_register"),
            data=json.dumps(self.data),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.exists())

    # Reject broken JSON instead of crashing the server.
    def test_invalid_json(self):
        response = self.client.post(
            reverse("api_register"),
            data="invalid-json",
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.token,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.exists())


class LoginAPITest(TestCase):

    def setUp(self):
        # Create an isolated user for authentication testing.
        self.password = "StrongPassword928!"

        self.user = User.objects.create_user(
            username="testmerchant", password=self.password
        )

        # Enable CSRF protection during tests.
        self.client = Client(enforce_csrf_checks=True)

        response = self.client.get(reverse("api_csrf"))
        self.token = response.json()["csrfToken"]

    # Reuse login requests across different test cases.
    def login(self, password):
        return self.client.post(
            reverse("api_login"),
            data=json.dumps({"username": "testmerchant", "password": password}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.token,
        )

        # Correct credentials must establish a session.

    def test_valid_login(self):
        response = self.login(self.password)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "testmerchant")
        self.assertEqual(self.client.session["_auth_user_id"], str(self.user.pk))
        self.assertIn("csrfToken", response.json())

    # Incorrect credentials must not establish a session.
    def test_invalid_password(self):
        response = self.login("WrongPassword!")

        self.assertEqual(response.status_code, 401)
        self.assertNotIn("_auth_user_id", self.client.session)

    # Prevent login requests without CSRF protection.
    def test_missing_csrf_token(self):
        response = self.client.post(
            reverse("api_login"),
            data=json.dumps({"username": "testmerchant", "password": self.password}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)


class SessionAPITest(TestCase):
    password = "StrongPassword928!"

    def setUp(self):
        self.user = User.objects.create_user(username="merchant", password=self.password)
        self.user.groups.add(Group.objects.create(name="Shop Owner"))
        self.client = Client(enforce_csrf_checks=True)
        self.token = self.client.get(reverse("api_csrf")).json()["csrfToken"]

    def post_json(self, route, payload, token=None):
        return self.client.post(
            reverse(route), data=json.dumps(payload), content_type="application/json",
            HTTP_X_CSRFTOKEN=self.token if token is None else token,
        )

    def sign_in(self):
        return self.post_json("api_login", {"username": self.user.username, "password": self.password})

    def test_current_user_requires_session_and_returns_public_identity(self):
        url = reverse("api_current_user")
        self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.sign_in().status_code, 200)
        response = self.client.get(url)
        self.assertEqual(response.json(), {"username": "merchant", "canAccessBusiness": True})
        self.assertIn("no-store", response["Cache-Control"])
        self.user.groups.clear()
        self.assertFalse(self.client.get(url).json()["canAccessBusiness"])

    def test_logout_requires_post_and_csrf_and_rotates_the_token(self):
        token = self.sign_in().json()["csrfToken"]
        logout_url = reverse("api_logout")
        self.assertEqual(self.client.get(logout_url).status_code, 405)
        self.assertEqual(self.client.post(logout_url).status_code, 403)
        self.assertEqual(self.post_json("api_logout", {}, self.token).status_code, 403)
        response = self.post_json("api_logout", {}, token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse("api_current_user")).status_code, 401)
        self.assertEqual(self.post_json("api_logout", {}, token).status_code, 403)
        self.assertEqual(self.post_json("api_logout", {}, response.json()["csrfToken"]).status_code, 200)

    def test_inactive_user_cannot_log_in_or_restore_session(self):
        self.assertEqual(self.sign_in().status_code, 200)
        self.token = self.client.get(reverse("api_csrf")).json()["csrfToken"]
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(reverse("api_current_user")).status_code, 401)
        self.assertEqual(self.sign_in().status_code, 401)

    def test_malformed_request_data_returns_validation_errors(self):
        for route, payload in (
            ("api_login", []),
            ("api_login", {"username": 2, "password": "example"}),
            ("api_login", {"username": "", "password": ""}),
            ("api_register", {"username": "array", "password1": ["invalid"]}),
        ):
            with self.subTest(route=route, payload=payload):
                self.assertEqual(self.post_json(route, payload).status_code, 400)
