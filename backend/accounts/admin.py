from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from sales.models import Shop


# Protect shop owners from accidental deletion
# and preserve their associated business records.
class ProtectedUserAdmin(UserAdmin):

    def has_delete_permission(self, request, obj=None):

        # Preserve Django's existing permission checks.
        if not super().has_delete_permission(request, obj):
            return False

        # Disable bulk user deletion.
        if obj is None:
            return False

        # Prevent deletion of users who own shops.
        return not Shop.objects.filter(owner=obj).exists()


# Replace Django's default user admin with
# our protected user administration.
admin.site.unregister(User)
admin.site.register(User, ProtectedUserAdmin)