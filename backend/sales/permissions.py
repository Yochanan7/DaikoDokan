from rest_framework.permissions import BasePermission


class IsShopOwnerOrAdmin(BasePermission):

    message = "You do not have permission to access this resource."

    def has_permission(self, request, view):
        user = request.user

        if not user.is_authenticated:
            return False

        if user.is_superuser:
            return True

        return user.groups.filter(
            name="Shop Owner"
        ).exists()