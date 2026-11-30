from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.db import transaction

from .forms import RegisterForm


def register_view(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                user = form.save()

                group, created = Group.objects.get_or_create(name="Shop Owner")

                user.groups.add(group)

            return redirect("login")

    else:
        form = RegisterForm()

    return render(request, "accounts/register.html", {"form": form})


@login_required
def dashboard_view(request):
    if request.user.is_superuser:
        role = "Administrator"

    elif request.user.groups.filter(name="Shop Owner").exists():
        role = "Shop Owner"

    else:
        role = "Unassigned"

    return render(request, "accounts/dashboard.html", {"role": role})
