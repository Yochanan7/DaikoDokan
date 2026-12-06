from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group, User

from sales.models import Shop


class SuperuserWriteAdmin:
    # User and group changes can grant permissions or reset an admin password.
    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(request, obj)


class ProtectedUserAdmin(SuperuserWriteAdmin, UserAdmin):
    def has_delete_permission(self, request, obj=None):
        # Disable bulk deletion and preserve accounts that own business records.
        return (
            obj is not None
            and super().has_delete_permission(request, obj)
            and not Shop.objects.filter(owner=obj).exists()
        )


class ProtectedGroupAdmin(SuperuserWriteAdmin, GroupAdmin):
    pass


admin.site.unregister(User)
admin.site.register(User, ProtectedUserAdmin)
admin.site.unregister(Group)
admin.site.register(Group, ProtectedGroupAdmin)
