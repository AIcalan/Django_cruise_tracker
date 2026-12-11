from django.db.models import DecimalField, ExpressionWrapper, F, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from tracker.models import Fare, Sailing
from trips.models import FareObservation
from users.currency_utils import CURRENCY_SYMBOLS, convert_price, get_user_currency


def index(request):
    return render(request, "trips/trip.html")




def sailing_price_history_json(request, external_id):
    sailing = get_object_or_404(Sailing, external_id=external_id)
    target_currency = get_user_currency(request)
    currency_symbol = CURRENCY_SYMBOLS.get(target_currency, f"{target_currency} ")

    observations = (
        FareObservation.objects.select_related("fare")
        .filter(fare__sailing=sailing)
        .order_by("recorded_at")
    )

    series = {}
    for obs in observations:
        source_currency = obs.fare.currency or "GBP"
        converted_price = convert_price(obs.price, from_currency=source_currency, to_currency=target_currency)
        converted_ppn = convert_price(obs.price_per_night, from_currency=source_currency, to_currency=target_currency)

        label = f"{obs.fare.cabin_category.title()} - {obs.fare.grade_name}"
        series.setdefault(label, []).append({
            "recorded_at": obs.recorded_at.isoformat(),
            "price": float(converted_price),
            "price_per_night": float(converted_ppn),
            "currency": target_currency,
            "currency_symbol": currency_symbol,
        })

    return JsonResponse({
        "external_id": sailing.external_id,
        "itinerary": sailing.itinerary_name,
        "departure_date": sailing.departure_date.isoformat(),
        "currency": target_currency,
        "currency_symbol": currency_symbol,
        "series": series,
    })



def price_drop(request):
    destination_filter = request.GET.get("destination", "").strip()
    cabin_filter = request.GET.get("cabin", "").strip().lower()

    # Annotate peak price from FareObservation (falls back to historical_median)
    qs = Fare.objects.filter(
        sailing__departure_date__gte=timezone.now().date(),
        current_price__isnull=False,
        historical_median__isnull=False,
        current_price__lt=F("historical_median"),
    )

    if cabin_filter in ("inside", "outside", "balcony", "suite"):
        qs = qs.filter(cabin_category=cabin_filter)

    if destination_filter:
        qs = qs.filter(
            Q(sailing__regions__contains=[destination_filter])
            | Q(sailing__destination_raw__icontains=destination_filter)
            | Q(sailing__itinerary_name__icontains=destination_filter)
        )

    drops = (
        qs.annotate(
            record_high=Max("observations__price"),
            savings=ExpressionWrapper(
                F("historical_median") - F("current_price"),
                output_field=DecimalField(max_digits=10, decimal_places=2),
            ),
            discount_pct=ExpressionWrapper(
                ((F("historical_median") - F("current_price")) * 100) / F("historical_median"),
                output_field=DecimalField(max_digits=5, decimal_places=1),
            ),
        )
        .select_related("sailing__ship", "sailing__cruise_line", "sailing__departure_port")
        .order_by("-discount_pct", "-last_price_changed_at")[:50]
    )

    # Distinct destination regions for the filter dropdown
    regions_set = set()
    for regions_list in Sailing.objects.values_list("regions", flat=True):
        if isinstance(regions_list, list):
            for r in regions_list:
                if r:
                    regions_set.add(r)
    destinations = sorted(
        [(r, r.replace("-", " ").title()) for r in regions_set],
        key=lambda x: x[1],
    )

    context = {
        "drops": drops,
        "destinations": destinations,
        "selected_destination": destination_filter,
        "selected_cabin": cabin_filter,
    }
    return render(request, "trips/price_drop.html", context)




