from datetime import timedelta
from django.utils import timezone
from .models import FareObservation


def get_fare_price_trend(fare_id: int, days: int = 90):
    cutoff = timezone.now() - timedelta(days=days)
    return (
        FareObservation.objects
        .filter(fare_id=fare_id, recorded_at__gte=cutoff)
        .values("recorded_at", "price", "price_per_night")
        .order_by("recorded_at")
    )

from django.db.models import F, ExpressionWrapper, DecimalField
from .models import Fare


def search_historical_drops(line_slug=None, cabin_category=None, max_price_per_night=None):
    qs = Fare.objects.select_related("sailing", "sailing__ship", "sailing__cruise_line").filter(
        historical_median__isnull=False,
        observation_count__gte=3,
    )

    if line_slug:
        qs = qs.filter(sailing__cruise_line_id=line_slug)
    if cabin_category:
        qs = qs.filter(cabin_category=cabin_category)
    if max_price_per_night:
        qs = qs.filter(current_price_per_night__lte=max_price_per_night)

    # Calculate percentage discount against the fare's own historical median
    qs = qs.annotate(
        discount_amount=ExpressionWrapper(
            F("historical_median") - F("current_price"),
            output_field=DecimalField(max_digits=10, decimal_places=2),
        ),
        discount_pct=ExpressionWrapper(
            ((F("historical_median") - F("current_price")) / F("historical_median")) * 100,
            output_field=DecimalField(max_digits=5, decimal_places=2),
        ),
    ).filter(discount_amount__gt=0).order_by("-discount_pct")

    return qs

import statistics
from .models import Sailing, Fare


def get_comparable_departures_median(sailing: Sailing):
    comparable_fares = Fare.objects.filter(
        sailing__ship=sailing.ship,
        sailing__itinerary_name=sailing.itinerary_name,
        sailing__nights=sailing.nights,
        current_price__isnull=False,
    ).values("cabin_category", "current_price")

    by_cabin = {}
    for row in comparable_fares:
        by_cabin.setdefault(row["cabin_category"], []).append(row["current_price"])

    return {
        cabin: statistics.median(prices)
        for cabin, prices in by_cabin.items()
        if len(prices) >= 3
    }

import statistics
from django.db import transaction
from django.utils import timezone
from .models import Fare, FareObservation


@transaction.atomic
def record_fare_price(fare: Fare, new_price: float, checked_at=None):
    checked_at = checked_at or timezone.now()
    price_per_night = round(new_price / fare.sailing.nights, 2)

    # 1. Insert time-series observation
    FareObservation.objects.create(
        fare=fare,
        recorded_at=checked_at,
        price=new_price,
        price_per_night=price_per_night,
    )

    # 2. Fetch all recorded prices for accurate median/low computation
    all_prices = list(
        fare.observations.values_list("price", flat=True)
    )

    if fare.current_price != new_price:
        fare.last_price_changed_at = checked_at

    if not fare.first_recorded_at:
        fare.first_recorded_at = checked_at

    fare.current_price = new_price
    fare.current_price_per_night = price_per_night
    fare.historical_low = min(all_prices)
    fare.historical_median = statistics.median(all_prices)
    fare.observation_count = len(all_prices)
    fare.last_checked_at = checked_at
    fare.save()

