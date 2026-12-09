from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model,login,logout,authenticate
from .forms import CustomUserCreationForm,CustomUserChangeForm,CustomLoginForm
from .yahoo_currency import get_yahoo_currencies, validate_yahoo_currency_code
from django.contrib import messages
from django.contrib.auth import login as auth_login
# Create your views here.
import stripe
from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt

stripe.api_key = settings.STRIPE_SECRET_KEY


# @login_required
# def create_checkout_session(request):
#     checkout_session = stripe.checkout.Session.create(
#         customer_email=request.user.email,  # Pre-fills email from Google Auth
#         client_reference_id=str(request.user.id),  # Links payment to Django User
#         payment_method_types=['card'],
#         line_items=[
#             {
#                 'price': 'price_1234567890',  # Replace with your Stripe Price ID
#                 'quantity': 1,
#             },
#         ],
#         mode='payment',  # Use 'subscription' for recurring billing
#         success_url='http://127.0.0.0:8000/users/upgrade/success/',
#         cancel_url='http://127.0.0.0:8000/users/upgrade/cancel/',
#     )
#     return redirect(checkout_session.url, code=303)

# @csrf_exempt
# def stripe_webhook(request):
#     payload = request.body
#     sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')

#     try:
#         event = stripe.Webhook.construct_event(
#             payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
#         )
#     except (ValueError, stripe.error.SignatureVerificationError):
#         return HttpResponse(status=400)

#     if event['type'] == 'checkout.session.completed':
#         session = event['data']['object']
#         user_id = session.get('client_reference_id')
#         # TODO: Update user's order/subscription status in your database using user_id

#     return HttpResponse(status=200)

DEFAULT_PREFS = {
    'departure_month': '2028-11',
    'cruise_line': 'Celebrity Cruises & Princess',
    'preferred_ships': 'Celebrity Equinox, Majestic Princess',
    'departure_port': 'Southampton, UK',
    'destination_port': 'Buenos Aires, Argentina',
    'must_pass_ports': 'Lisbon, Casablanca, Montevideo, Ushuaia',
    'currency': 'HKD',
    'target_min': '1100',
    'target_max': '2200',
}


def index(request):
    return render(request, 'tracker/index.html')

def register(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            return redirect('tracker:index')
    else:
        form = CustomUserCreationForm()
    return render(request, 'users/register.html', {'form': form})



def preferences(request):
    if request.method == 'POST':
        return redirect('users:dashboard')
    return render(request, 'users/preferences.html')

def dashboard(request):
    currencies = get_yahoo_currencies()
    prefs = request.session.get('user_prefs', DEFAULT_PREFS.copy())

    if request.method == 'POST':
        selected_currency = (request.POST.get('currency') or '').strip().upper()
        if not validate_yahoo_currency_code(selected_currency):
            messages.error(request, f"Invalid or unsupported Yahoo Finance currency code: {selected_currency}")
        else:
            prefs = {
                'departure_month': request.POST.get('departure_month', prefs['departure_month']),
                'cruise_line': request.POST.get('cruise_line', prefs['cruise_line']),
                'preferred_ships': request.POST.get('preferred_ships', prefs['preferred_ships']),
                'departure_port': request.POST.get('departure_port', prefs['departure_port']),
                'destination_port': request.POST.get('destination_port', prefs['destination_port']),
                'must_pass_ports': request.POST.get('must_pass_ports', prefs['must_pass_ports']),
                'currency': selected_currency,
                'target_min': request.POST.get('target_min', prefs['target_min']),
                'target_max': request.POST.get('target_max', prefs['target_max']),
            }
            request.session['user_prefs'] = prefs
            messages.success(request, f"Preferences saved! Display currency validated via Yahoo Finance ({selected_currency}).")
        return redirect('users:dashboard')

    return render(request, 'users/dashboard.html', {
        'currencies': currencies,
        'prefs': prefs,
    })

# def login_view(request):
#     if request.method == 'POST':
#         provider = request.POST.get('provider')
#         email = (request.POST.get('email') or '').strip()
#         request.session['is_logged_in'] = True
#         request.session['user_name'] = 'Charlotte Chan'
#         request.session['user_email'] = email if email else f"charlotte.{provider.lower()}@example.com" if provider else 'charlotte@example.com'
#         if 'user_prefs' not in request.session:
#             request.session['user_prefs'] = DEFAULT_PREFS.copy()
#         messages.success(request, f"Welcome back! You are now logged in{f' via {provider}' if provider else ''}.")
#         return redirect('users:dashboard')
#     return render(request, 'users/login.html')

def login_view(request):
    if request.user.is_authenticated:
        return redirect("tracker:index")

    if request.method == "POST":
        form = CustomLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            auth_login(request, user)

            # Handle "Remember me" checkbox from login.html
            if not request.POST.get("remember_me"):
                request.session.set_expiry(0)  # Expires when browser closes

            messages.success(request, f"Welcome back, {user.username}!")
            return redirect("tracker:index")
    else:
        form = CustomLoginForm()

    return render(request, "users/login.html", {"form": form})


def logout_view(request):
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("users:login")



def alerts(request):
    if request.method == 'POST':
        return redirect('users:alerts')
    return render(request, 'users/alerts.html')

def signup(request):
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()  # Saves the new CustomUser to the database
            auth_login(request, user, backend='django.contrib.auth.backends.ModelBackend')  # Logs them in automatically
            return redirect("tracker:index")
        else:
            print(form.errors)
    else:
        form = CustomUserCreationForm()

    return render(request, "users/register.html", {"form": form})




def upgrade(request):
    return render(request, 'users/upgrade.html')

def stripe_checkout(request):
    return redirect('users:dashboard')
