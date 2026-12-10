from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

def pro_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_pro:
            messages.info(request, "Upgrade to the Pro plan to access this feature.")
            return redirect("users:upgrade")  # Replace with your upgrade URL name
        return view_func(request, *args, **kwargs)
    return _wrapped_view



