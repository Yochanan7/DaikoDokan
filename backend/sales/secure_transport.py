from urllib.parse import urlsplit

from django.conf import settings
from rest_framework.exceptions import PermissionDenied

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def require_secure_transport(request, message):
    loopback_dev = (
        settings.DEBUG
        and request.META.get("REMOTE_ADDR") in LOOPBACK_HOSTS
        and urlsplit(f"//{request.get_host()}").hostname in LOOPBACK_HOSTS
    )
    if not request.is_secure() and not loopback_dev:
        raise PermissionDenied(message)
