from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import os
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    login as auth_login,
    logout,
)
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db.models import Case, DecimalField, ExpressionWrapper, F, Min, Q, Value, When
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from dotenv import load_dotenv
import stripe

from tracker.models import CruiseLine, Fare, Sailing
from users.decorators import pro_required

from .currency_utils import CURRENCY_SYMBOLS, convert_price, get_user_currency
from .forms import CustomLoginForm, CustomUserChangeForm, CustomUserCreationForm
from .models import Booking, PriceAlert, UserCruisePreference
from .yahoo_currency import get_yahoo_currencies, validate_yahoo_currency_code



load_dotenv()
# updated on 20206-11-18 -end
# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
# updated on 20206-11-18 -begin
EMAIL_HOST_USER =os.getenv("EMAIL_HOST_USER")
# Create your views here.

User = get_user_model()
stripe.api_key = settings.STRIPE_SECRET_KEY


YAHOO_CURRENCIES = [
    {"code": "GBP", "name": "British Pound", "yahoo_symbol": "GBPUSD=X", "symbol": "£"},
    {"code": "USD", "name": "US Dollar", "yahoo_symbol": "USDUSD=X", "symbol": "$"},
    {"code": "EUR", "name": "Euro", "yahoo_symbol": "EURUSD=X", "symbol": "€"},
    {"code": "CAD", "name": "Canadian Dollar", "yahoo_symbol": "CADUSD=X", "symbol": "CA$"},
    {"code": "AUD", "name": "Australian Dollar", "yahoo_symbol": "AUDUSD=X", "symbol": "A$"},
    {"code": "HKD", "name": "Hong Kong Dollar", "yahoo_symbol": "HKDUSD=X", "symbol": "HK$"},
    {"code": "SGD", "name": "Singapore Dollar", "yahoo_symbol": "SGDUSD=X", "symbol": "S$"},
]
VALID_CURRENCY_CODES = {c["code"]: c["symbol"] for c in YAHOO_CURRENCIES}



@login_required
def create_booking(request, fare_id=None):
    target_fare_id = fare_id or request.POST.get("fare_id") or request.GET.get("fare_id")
    if not target_fare_id or not str(target_fare_id).isdigit():
        messages.error(request, "Please select a valid cabin option.")
        return redirect("tracker:results")

    fare = get_object_or_404(
        Fare.objects.select_related(
            "sailing",
            "sailing__ship",
            "sailing__cruise_line",
            "sailing__departure_port",
        ),
        id=int(target_fare_id),
    )

    if request.method == "POST":
        try:
            guests = max(1, min(int(request.POST.get("guests_count", 2)), 10))
        except ValueError:
            guests = 2

        notes = request.POST.get("notes", "").strip()
        price_pp = fare.current_price or Decimal("0.00")
        total = price_pp * Decimal(guests)

        booking = Booking.objects.create(
            user=request.user,
            fare=fare,
            guests_count=guests,
            price_per_person=price_pp,
            total_amount=total,
            currency=fare.currency,
            status=Booking.Status.CONFIRMED,
            notes=notes,
        )

                # Send booking details email to the cruise line
        sailing = fare.sailing
        default_sender = (
            #getattr(settings, "DEFAULT_FROM_EMAIL", None) or
            getattr(settings, "EMAIL_HOST_USER", None)
            #or "noreply@example.com"
        )
        cruise_line_email = sailing.cruise_line.booking_email or default_sender

        subject = (
            f"New Cruise Booking [{booking.booking_reference}] – "
            f"{sailing.ship.name} ({sailing.departure_date:%Y-%m-%d})"
        )
        body = (
            f"Booking Reference: {booking.booking_reference}\n"
            f"Cruise Line: {sailing.cruise_line.name}\n"
            f"Ship: {sailing.ship.name}\n"
            f"Itinerary: {sailing.nights}-Night {sailing.itinerary_name or sailing.destination_raw}\n"
            f"Departure Port: {sailing.departure_port.name}\n"
            f"Sailing Dates: {sailing.departure_date:%b %d, %Y} – {sailing.return_date:%b %d, %Y}\n"
            f"Cabin Category: {fare.get_cabin_category_display()} ({fare.grade_name})\n"
            f"Guests: {booking.guests_count}\n"
            f"Rate Per Person: {booking.price_per_person} {booking.currency}\n"
            f"Total Amount: {booking.total_amount} {booking.currency}\n"
            f"Passenger: {request.user.get_full_name() or request.user.username} ({request.user.email})\n"
            f"Notes: {booking.notes or 'None'}\n"
        )

        try:
            send_mail(
                subject=subject,
                message=body,
                from_email=default_sender,
                recipient_list=[cruise_line_email],
                fail_silently=False,
            )
            messages.success(
                request,
                f"Booking {booking.booking_reference} confirmed! Details sent to {sailing.cruise_line.name}.",
            )
        except Exception:
            messages.warning(
                request,
                f"Booking {booking.booking_reference} saved to your history, but email delivery failed (check SMTP settings).",
            )


        return redirect("users:dashboard")

    return render(request, "tracker/book_fare.html", {"fare": fare})




def _parse_decimal(val):
    if not val or not str(val).strip():
        return None
    try:
        return Decimal(str(val).strip())
    except InvalidOperation:
        return None





@login_required
def dashboard(request):
    today = timezone.localdate()
    prefs, _ = UserCruisePreference.objects.get_or_create(user=request.user)

    if request.method == "POST":
        prefs.departure_month = request.POST.get("departure_month", "").strip()
        prefs.cruise_line = request.POST.get("cruise_line", "All Cruise Lines").strip()
        prefs.preferred_ships = request.POST.get("preferred_ships", "").strip()
        prefs.departure_port = request.POST.get("departure_port", "").strip()
        prefs.destination_port = request.POST.get("destination_port", "").strip()
        prefs.must_pass_ports = request.POST.get("must_pass_ports", "").strip()

        currency = request.POST.get("currency", "GBP").upper().strip()
        if validate_yahoo_currency_code(currency):
            prefs.currency = currency

        prefs.target_min = _parse_decimal(request.POST.get("target_min"))
        prefs.target_max = _parse_decimal(request.POST.get("target_max"))
        prefs.save()

        messages.success(request, "Your cruise preferences have been updated!")
        return redirect("users:dashboard")

    # 1. Fetch user's real Booking records (ordered soonest departure first)
    bookings_qs = (
        Booking.objects.filter(user=request.user)
        .select_related(
            "fare",
            "fare__sailing",
            "fare__sailing__ship",
            "fare__sailing__cruise_line",
        )
        .order_by("fare__sailing__departure_date")
    )
    bookings = list(bookings_qs)
    for b in bookings:
        b.currency_symbol = CURRENCY_SYMBOLS.get(b.currency, "£")

    # Nearest confirmed future booking for the countdown widget
    next_booking = (
        bookings_qs.filter(
            status=Booking.Status.CONFIRMED,
            fare__sailing__departure_date__gte=today,
        )
        .order_by("fare__sailing__departure_date")
        .first()
    )

    # 2. Fetch user's active PriceAlert records
    active_alerts = (
        PriceAlert.objects.filter(user=request.user, is_active=True)
        .select_related("sailing", "sailing__ship", "fare")
    )

    # 3. Query future sailings matching saved preferences
    matching_qs = (
        Sailing.objects.all()
        .select_related("cruise_line", "ship", "departure_port", "end_port")
        .annotate(min_price=Min("fares__current_price", filter=Q(fares__current_price__isnull=False)))
        .filter(departure_date__gte=today)
    )

    if prefs.departure_month and "-" in prefs.departure_month:
        try:
            y_str, m_str = prefs.departure_month.split("-", 1)
            matching_qs = matching_qs.filter(
                departure_date__year=int(y_str),
                departure_date__month=int(m_str),
            )
        except ValueError:
            pass

    if prefs.cruise_line and prefs.cruise_line != "All Cruise Lines":
        matching_qs = matching_qs.filter(
            Q(cruise_line__slug__iexact=prefs.cruise_line)
            | Q(cruise_line__name__icontains=prefs.cruise_line)
        )

    if prefs.preferred_ships:
        ship_q = Q()
        for term in [s.strip() for s in prefs.preferred_ships.split(",") if s.strip()]:
            ship_q |= Q(ship__name__icontains=term)
        if ship_q:
            matching_qs = matching_qs.filter(ship_q)

    if prefs.departure_port:
        matching_qs = matching_qs.filter(departure_port__name__icontains=prefs.departure_port)

    if prefs.destination_port:
        matching_qs = matching_qs.filter(
            Q(destination_raw__icontains=prefs.destination_port)
            | Q(itinerary_name__icontains=prefs.destination_port)
            | Q(ports__name__icontains=prefs.destination_port)
        )

    if prefs.must_pass_ports:
        for waypoint in [p.strip() for p in prefs.must_pass_ports.split(",") if p.strip()]:
            matching_qs = matching_qs.filter(ports__name__icontains=waypoint)

    if prefs.target_min is not None:
        matching_qs = matching_qs.filter(min_price__gte=prefs.target_min)
    if prefs.target_max is not None:
        matching_qs = matching_qs.filter(min_price__lte=prefs.target_max)

    matching_count = matching_qs.distinct().count()
    is_fallback_matches = False

    if matching_count == 0:
        matching_qs = (
            Sailing.objects.filter(departure_date__gte=today)
            .select_related("cruise_line", "ship", "departure_port", "end_port")
            .annotate(min_price=Min("fares__current_price", filter=Q(fares__current_price__isnull=False)))
        )
        matching_count = matching_qs.distinct().count()
        is_fallback_matches = True

    matching_sailings = list(matching_qs.distinct().order_by("departure_date", "min_price")[:5])

    # 4. Checklist completeness (only explicit user-set values count)
    has_line = bool(prefs.cruise_line and prefs.cruise_line != "All Cruise Lines")
    has_budget = prefs.target_min is not None or prefs.target_max is not None
    checklist_items = [
        bool(prefs.departure_month),
        has_line,
        has_budget,
    ]
    checklist_filled = sum(checklist_items)
    checklist_percent = round((checklist_filled / 3) * 100)

    SYMBOL_MAP = {
        "GBP": "£",
        "USD": "$",
        "EUR": "€",
        "CAD": "CA$",
        "AUD": "A$",
        "HKD": "HK$",
        "SGD": "S$",
        "JPY": "¥",
    }

    currencies = []
    for c in get_yahoo_currencies():
        item = dict(c)
        code = item["code"]
        item["symbol"] = SYMBOL_MAP.get(code) or CURRENCY_SYMBOLS.get(code, "")
        currencies.append(item)

    context = {
        "prefs": prefs,
        "has_line": has_line,
        "has_budget": has_budget,
        "checklist_filled": checklist_filled,
        "checklist_percent": checklist_percent,
        "currencies": currencies,
        "currency_symbol": SYMBOL_MAP.get(prefs.currency) or CURRENCY_SYMBOLS.get(prefs.currency, prefs.currency),
        "cruise_lines": CruiseLine.objects.order_by("name"),
        "bookings": bookings,
        "next_booking": next_booking,
        "active_alerts": active_alerts,
        "active_alerts_count": active_alerts.count(),
        "matching_sailings": matching_sailings,
        "matching_count": matching_qs.distinct().count(),
        "saved_routes_count": len([p for p in [prefs.departure_port, prefs.destination_port, prefs.must_pass_ports] if p]),
    }
    return render(request, "users/dashboard.html", context)








@login_required
def preferences(request):
    if request.method == 'POST' or ( not request.user.is_pro):
        return redirect('users:dashboard')
    return render(request, 'users/preferences.html')


# Currencies where Stripe expects whole numbers (no * 100 cents multiplier)
ZERO_DECIMAL_CURRENCIES = {"jpy", "krw", "vnd"}

@login_required
def create_checkout_session(request):
    try:
        # 1. Get user's preferred currency & convert base $9.99 USD price
        target_currency = get_user_currency(request)  # e.g., "GBP", "HKD", "USD"
        stripe_currency = target_currency.lower()

        base_monthly_usd = Decimal("9.99")
        converted_price = convert_price(
            base_monthly_usd, from_currency="USD", to_currency=target_currency
        )

        # Convert to Stripe's smallest currency unit (e.g., 9.99 -> 999)
        if stripe_currency in ZERO_DECIMAL_CURRENCIES:
            unit_amount = int(converted_price.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        else:
            unit_amount = int((converted_price * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

        # 2. Build dynamic URLs matching the exact host the user is currently on
        success_url = (
            request.build_absolute_uri(reverse("users:payment-success"))
            + "?session_id={CHECKOUT_SESSION_ID}"
        )
        cancel_url = request.build_absolute_uri(reverse("users:payment-cancel"))

        checkout_session = stripe.checkout.Session.create(
            client_reference_id=str(request.user.id),
            customer_email=request.user.email,
            line_items=[
                {
                    "price_data": {
                        "currency": stripe_currency,
                        "unit_amount": unit_amount,
                        "product_data": {
                            "name": "Bussola Pro Plan (Monthly)",
                        },
                    },
                    "quantity": 1,
                },
            ],
            mode="payment",
            success_url=success_url,
            cancel_url=cancel_url,
        )
        return redirect(checkout_session.url, code=303)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=400)



@csrf_exempt
def stripe_webhook(request):
    payload = request.body
    sig_header = request.META.get("HTTP_STRIPE_SIGNATURE")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except (ValueError, stripe.error.SignatureVerificationError):
        return HttpResponse(status=400)

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"].to_dict()

        customer_details = session.get("customer_details") or {}
        customer_email = (
            customer_details.get("email")
            or session.get("customer_email")
        )

        if customer_email:
            try:
                user = User.objects.get(email__iexact=customer_email)
                user.plan = User.Plan.PRO
                user.stripe_customer_id = session.get("customer")
                user.stripe_subscription_id = session.get("subscription")
                user.save()
            except User.DoesNotExist:
                print(f"No user found with email: {customer_email}")

    return HttpResponse(status=200)
        

@login_required
def payment_success(request):
    session_id = request.GET.get("session_id")
    stripe_email = "No session_id found"

    if session_id:
        try:
            session_obj = stripe.checkout.Session.retrieve(session_id)
            session = session_obj.to_dict()

            customer_details = session.get("customer_details") or {}
            stripe_email = (
                customer_details.get("email")
                or session.get("customer_email")
                or "No email in Stripe session"
            )

            # Immediately upgrade if Stripe confirms payment succeeded
            if session.get("payment_status") == "paid":
                request.user.plan = User.Plan.PRO
                if session.get("customer"):
                    request.user.stripe_customer_id = session.get("customer")
                if session.get("subscription"):
                    request.user.stripe_subscription_id = session.get("subscription")
                request.user.save(
                    update_fields=["plan", "stripe_customer_id", "stripe_subscription_id"]
                )
        except Exception as e:
            stripe_email = f"Error: {str(e)}"

    return render(
        request,
        "users/success.html",
        {
            "stripe_email": stripe_email,
            "django_email": getattr(request.user, "email", "Not logged in"),
        },
    )




def payment_cancel(request):
    return render(request, "users/cancel.html")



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




@pro_required
@login_required
def alerts(request):
    user_currency = get_user_currency(request)

    if request.method == "POST":
        action = request.POST.get("action", "create")

        if action == "delete":
            alert_id = request.POST.get("alert_id")
            alert_obj = get_object_or_404(PriceAlert, id=alert_id, user=request.user)
            alert_obj.delete()
            messages.success(request, "Price alert removed.")
            return redirect("users:alerts")

        if action == "update":
            alert_id = request.POST.get("alert_id")
            alert_obj = get_object_or_404(PriceAlert, id=alert_id, user=request.user)
            new_target = _parse_decimal(request.POST.get("target_price"))
            if new_target and new_target > 0:
                # Convert user-entered amount back to the alert's stored currency
                alert_obj.target_price = convert_price(
                    new_target, from_currency=user_currency, to_currency=alert_obj.currency
                )
                alert_obj.save(update_fields=["target_price"])
                messages.success(request, "Target price updated.")
            else:
                messages.error(request, "Please enter a valid target price.")
            return redirect("users:alerts")

        sailing_id = request.POST.get("sailing_id", "").strip()
        cabin_type = request.POST.get("cabin_type", "").strip().lower()
        target_price = _parse_decimal(request.POST.get("target_price"))

        if not sailing_id.isdigit() or not target_price or target_price <= 0:
            messages.error(request, "Please select a sailing and enter a valid target price.")
            return redirect("users:alerts")

        sailing = get_object_or_404(Sailing, id=int(sailing_id))

        selected_fare = None
        if cabin_type and cabin_type != "any":
            selected_fare = (
                Fare.objects.filter(
                    sailing=sailing,
                    cabin_category=cabin_type,
                    current_price__isnull=False,
                )
                .order_by("current_price")
                .first()
            )

        sample_fare = selected_fare or sailing.fares.first()
        fare_currency = sample_fare.currency if sample_fare else "GBP"

        stored_target = convert_price(
            target_price, from_currency=user_currency, to_currency=fare_currency
        )

        PriceAlert.objects.update_or_create(
            user=request.user,
            sailing=sailing,
            fare=selected_fare,
            defaults={
                "target_price": stored_target,
                "currency": fare_currency,
                "is_active": True,
            },
        )
        messages.success(request, f"Price alert saved for {sailing.ship.name}!")
        return redirect("users:alerts")

    user_alerts = list(
        PriceAlert.objects.filter(user=request.user, is_active=True)
        .select_related("sailing", "sailing__ship", "sailing__cruise_line", "fare")
        .prefetch_related("sailing__fares")
    )

    for alert in user_alerts:
        if alert.fare and alert.fare.current_price is not None:
            alert.current_price = alert.fare.current_price
            alert.cabin_display = f"{alert.fare.get_cabin_category_display()} ({alert.fare.grade_name})"
        else:
            lowest = (
                alert.sailing.fares.filter(current_price__isnull=False)
                .order_by("current_price")
                .first()
            )
            alert.current_price = lowest.current_price if lowest else None
            alert.cabin_display = "Any Cabin"

        alert.is_triggered = (
            alert.current_price is not None and alert.current_price <= alert.target_price
        )
        # Pre-calculate converted target value for the inline update <input>
        alert.converted_target_price = convert_price(
            alert.target_price, from_currency=alert.currency, to_currency=user_currency
        )

    user_alerts.sort(key=lambda a: (not a.is_triggered, -a.id))

    sailings_list = (
        Sailing.objects.select_related("ship", "cruise_line")
        .order_by("departure_date", "ship__name")[:200]
    )
    preselected_sailing_id = request.GET.get("sailing", "")

    context = {
        "alerts": user_alerts,
        "sailings_list": sailings_list,
        "preselected_sailing_id": int(preselected_sailing_id) if preselected_sailing_id.isdigit() else None,
    }
    return render(request, "users/alerts.html", context)








def signup(request):
    next_url = request.GET.get("next") or request.POST.get("next")

    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()  # Saves the new CustomUser to the database
            auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")

            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect("tracker:index")
        else:
            print(form.errors)
    else:
        form = CustomUserCreationForm()

    return render(request, "users/register.html", {"form": form, "next": next_url})






def stripe_checkout(request):
    return redirect('users:dashboard')





@login_required
@require_POST
def cancel_booking(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)

    if booking.status in [Booking.Status.PENDING, Booking.Status.CONFIRMED]:
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status", "updated_at"])
        messages.success(
            request, f"Booking {booking.booking_reference} has been cancelled."
        )
    else:
        messages.warning(
            request, f"Booking {booking.booking_reference} cannot be cancelled."
        )

    # Redirects back to wherever the user clicked Cancel (dashboard or booking_history)
    return redirect(request.META.get("HTTP_REFERER") or "users:dashboard")




@login_required
def booking_history(request):
    bookings = (
        Booking.objects.filter(user=request.user)
        .select_related("fare__sailing__ship", "fare__sailing__cruise_line")
    )
    return render(request, "users/booking_history.html", {"bookings": bookings})



# Price Alert 


@login_required
def manage_price_alerts(request):
    # Same page as the main alerts view (which provides the full context)
    return alerts(request)



@login_required
def create_price_alert(request, fare_id):
    fare = get_object_or_404(Fare, id=fare_id)

    if request.method == "POST":
        target_price = request.POST.get("target_price")
        PriceAlert.objects.update_or_create(
            user=request.user,
            sailing=fare.sailing,
            fare=fare,
            defaults={
                "target_price": target_price,
                "currency": fare.currency,
                "is_active": True,
            },
        )
        messages.success(request, "Price alert saved!")
        return redirect("users:alerts")

    # No dedicated form template; send users to the alerts page to create it
    return redirect("users:alerts")



@login_required
@require_POST
def cancel_price_alert(request, alert_id):
    alert = get_object_or_404(PriceAlert, id=alert_id, user=request.user)

    # Deactivate (keeps history) — or use alert.delete() to remove completely
    alert.is_active = False
    alert.save(update_fields=["is_active"])
    messages.success(
        request, f"Price alert for {alert.sailing.itinerary_name} cancelled."
    )

    return redirect("users:alerts")


@pro_required
def pro_itinerary_analytics(request):
    # Only users with plan == 'PRO' will reach this code
    sailings = (
        Sailing.objects.filter(departure_date__gte=timezone.localdate())
        .select_related("ship")
        .order_by("departure_date")[:100]
    )
    return render(request, "tracker/pro_analytics.html", {"sailings": sailings})



def pricing_view(request):  # Use your existing view name
    target_currency = get_user_currency(request)
    currency_symbol = CURRENCY_SYMBOLS.get(target_currency, f"{target_currency} ")

    # Convert base $9.99 USD monthly price to user's preferred currency
    base_monthly_usd = Decimal("9.99")
    pro_monthly_price = convert_price(
        base_monthly_usd, from_currency="USD", to_currency=target_currency
    )

    return render(request, "users/upgrade.html", {
        "target_currency": target_currency,
        "currency_symbol": currency_symbol,
        "pro_monthly_price": pro_monthly_price,  # fixed space in key name
    })
