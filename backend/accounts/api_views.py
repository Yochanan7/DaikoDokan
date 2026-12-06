import json

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import Group, User
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token, rotate_token
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .forms import RegisterForm


def read_json_object(request):
    try:
        data = json.loads(request.body)
    except (ValueError, RecursionError):
        return None, JsonResponse({"error": "Invalid JSON."}, status=400)

    if not isinstance(data, dict):
        return None, JsonResponse({"error": "Expected a JSON object."}, status=400)

    return data, None


# Give React a CSRF token for protected requests.
@never_cache
@require_GET
@ensure_csrf_cookie
def csrf_view(request):
    return JsonResponse({"csrfToken": get_token(request)})


# Register shopkeepers using existing password and form validation.
@never_cache
@require_POST
@csrf_protect
def register_view(request):
    data, error = read_json_object(request)
    if error is not None:
        return error

    if any(key in data and not isinstance(data[key], str) for key in RegisterForm.Meta.fields):
        return JsonResponse({"error": "Registration fields must be text."}, status=400)

    form = RegisterForm(data)

    # Return validation errors for the React interface.
    if not form.is_valid():
        return JsonResponse({"errors": form.errors.get_json_data()}, status=400)

    # Create the account and assign its role together.
    try:
        with transaction.atomic():
            user = form.save()
            group, _ = Group.objects.get_or_create(name="Shop Owner")
            user.groups.add(group)
    except IntegrityError:
        # Catch another registration claiming the name after form validation.
        if not User.objects.filter(username=form.cleaned_data["username"]).exists():
            raise
        return JsonResponse(
            {"errors": {"username": [{"message": "This username is already taken."}]}},
            status=400,
        )

    return JsonResponse({"message": "Registration successful."}, status=201)


# Verify credentials and establish a secure session.
@never_cache
@require_POST
@csrf_protect
def login_view(request):
    data, error = read_json_object(request)
    if error is not None:
        return error

    username = data.get("username")
    password = data.get("password")

    # Reject missing or invalid credential types.
    if not isinstance(username, str) or not username.strip() or not isinstance(password, str) or not password:
        return JsonResponse(
            {"error": "Username and password are required."}, status=400
        )

    # Ask Django to verify the credentials.
    user = authenticate(request, username=username, password=password)

    if user is None:
        return JsonResponse({"error": "Invalid username or password."}, status=401)

    # Establish the session and return a fresh CSRF token.
    login(request, user)

    return JsonResponse(
        {
            "message": "Login successful.",
            "username": user.username,
            "csrfToken": get_token(request),
        }
    )

@never_cache
@require_GET
def current_user_view(request):
    user = request.user
    if not user.is_authenticated or not user.is_active:
        return JsonResponse({"error": "Please sign in."}, status=401)

    can_access_business = user.is_superuser or user.groups.filter(name="Shop Owner").exists()
    return JsonResponse({"username": user.username, "canAccessBusiness": can_access_business})


@never_cache
@require_POST
@csrf_protect
def logout_view(request):
    logout(request)
    rotate_token(request)
    return JsonResponse({"csrfToken": get_token(request)})
