from django import forms
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods


class TrainerSignup(UserCreationForm):
    email = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    class Meta(UserCreationForm.Meta):
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered. Try signing in.")
        return email


@sensitive_post_parameters("password1", "password2")
@never_cache
@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "GET":
        return render(request, "signup.html", {"form": TrainerSignup()})

    # Basic per-process backstop. Use only the server-provided client address.
    address = request.META.get("REMOTE_ADDR") or "unknown"
    key = "signup:" + salted_hmac("signup", address).hexdigest()
    cache.add(key, 0, 600)
    try:
        attempts = cache.incr(key)
    except ValueError:  # The window expired between add and increment.
        cache.add(key, 1, 600)
        attempts = 1
    if attempts > 10:
        response = render(request, "signup.html", {"limited": True}, status=429)
        response["Retry-After"] = "600"
        return response

    form = TrainerSignup(request.POST)
    if form.is_valid():
        try:
            with transaction.atomic():
                trainer = form.save()
        except IntegrityError:
            form.add_error("username", "That username is taken. Choose another.")
        else:
            login(request, trainer)
            return redirect("home")
    return render(request, "signup.html", {"form": form})
