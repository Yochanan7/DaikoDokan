from datetime import datetime

from django.core.checks import Error, Tags, register
from django.db import connections


@register(Tags.database)
def check_reporting_timezone(app_configs, databases=None, **kwargs):
    errors = []
    for alias in databases or ():
        connection = connections[alias]
        if connection.vendor != "mysql":
            continue
        with connection.cursor() as cursor:
            cursor.execute("SELECT CONVERT_TZ('2026-01-01 18:15:00', 'UTC', 'Asia/Kathmandu')")
            if cursor.fetchone()[0] != datetime(2026, 1, 2):
                errors.append(Error(
                    f"MySQL database {alias} cannot convert UTC to Asia/Kathmandu.",
                    hint="Load MySQL named time zones before running sales reports or receipt filters.",
                    id="sales.E001",
                ))
    return errors
