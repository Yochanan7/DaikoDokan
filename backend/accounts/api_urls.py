from django.urls import path
from . import api_views

# Keep authentication API routes separate from HTML pages.
urlpatterns = [
    path("csrf/", api_views.csrf_view, name="api_csrf"),
    path("register/", api_views.register_view, name="api_register"),
    path("login/", api_views.login_view, name="api_login"),
    path("me/", api_views.current_user_view, name="api_current_user"),
    path("logout/", api_views.logout_view, name="api_logout"),
]
