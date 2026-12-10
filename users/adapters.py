import uuid
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.shortcuts import redirect

User = get_user_model()

class CustomSocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        if sociallogin.is_existing:
            return

        email = (sociallogin.user.email or "").strip()
        if not email and sociallogin.email_addresses:
            email = sociallogin.email_addresses[0].email.strip()

        if email:
            existing_user = User.objects.filter(email__iexact=email).first()
            if existing_user:
                sociallogin.connect(request, existing_user)
                return

        if sociallogin.state.get("process") == "signup":
            return

        messages.info(
            request,
            "No Bussola account found for that Google email. Please sign up first.",
        )
        raise ImmediateHttpResponse(redirect("users:signup"))

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        if not user.username:
            base_username = (user.email or "user").split("@")[0]
            user.username = f"{base_username}_{uuid.uuid4().hex[:6]}"
        return user
