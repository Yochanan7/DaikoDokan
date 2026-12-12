from django.apps import AppConfig


class SalesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'sales'

    def ready(self):
        from django.contrib.auth.signals import user_logged_out
        from .scanner import close_session_pairings
        from . import checks  # Register the MySQL time-zone check.

        user_logged_out.connect(close_session_pairings, dispatch_uid="sales.close_session_pairings")
