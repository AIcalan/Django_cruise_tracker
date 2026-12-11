from django.db.models import DecimalField, ExpressionWrapper, F, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from tracker.models import Fare, Sailing
from trips.models import FareObservation


def index(request):
    return render(request, "trips/trip.html")


def sailing_price_history_json(request, external_id):
    sailing = get_object_or_404(Sailing, external_id=external_id)

    observations = (
        FareObservation.objects.select_related("fare")
        .filter(fare__sailing=sailing)
        .order_by("recorded_at")
    )

    series = {}
    for obs in observations:
        label = f"{obs.fare.cabin_category.title()} - {obs.fare.grade_name}"
        series.setdefault(label, []).append({
            "recorded_at": obs.recorded_at.isoformat(),
            "price": float(obs.price),
            "price_per_night": float(obs.price_per_night),
            "currency": obs.fare.currency,
        })

    return JsonResponse({
        "external_id": sailing.external_id,
        "itinerary": sailing.itinerary_name,
        "departure_date": sailing.departure_date.isoformat(),
        "series": series,
    })


from decimal import Decimal, ROUND_HALF_UP
from django.db import connection
from django.shortcuts import render
from django.utils import timezone
from users.currency_utils import CURRENCY_SYMBOLS, convert_price, get_user_currency


def _to_decimal(val):
    if val is None:
        return None
    return val if isinstance(val, Decimal) else Decimal(str(val))


def price_drop(request):
    destination_filter = request.GET.get("destination", "").strip()
    cabin_filter = request.GET.get("cabin", "").strip().lower()
    today = timezone.now().date()

    # Get user's preferred currency (falls back to GBP)
    target_currency = get_user_currency(request)
    currency_symbol = CURRENCY_SYMBOLS.get(target_currency, f"{target_currency} ")

    # 1. Dropdown options directly from tracker_sailing.regions (jsonb array)
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT DISTINCT jsonb_array_elements_text(regions) AS region
            FROM public.tracker_sailing
            WHERE jsonb_typeof(regions) = 'array'
            ORDER BY region ASC;
        """)
        destinations = [
            (r[0], r[0].replace("-", " ").title())
            for r in cursor.fetchall()
            if r[0]
        ]

    # 2. Main price-drop query (FIXED: JOIN on s.id = f.sailing_id)
    sql = """
        SELECT
            f.id AS fare_id,
            f.sailing_id,
            s.ship_id,
            sh.name AS ship_name,
            s.cruise_line_id,
            cl.name AS cruise_line_name,
            s.itinerary_name,
            s.nights,
            s.departure_date,
            s.destination_raw,
            s.regions,
            f.cabin_category,
            f.grade_name,
            f.currency,
            f.current_price,
            p.record_high,
            p.record_high_at,
            ROUND(((f.current_price - p.record_high) / p.record_high) * 100, 2) AS drop_pct
        FROM public.tracker_fare f
        JOIN public.tracker_sailing s ON s.id = f.sailing_id
        LEFT JOIN public.tracker_ship sh ON sh.slug = s.ship_id
        LEFT JOIN public.tracker_cruiseline cl ON cl.slug = s.cruise_line_id
        JOIN (
            SELECT DISTINCT ON (fare_id)
                fare_id,
                price AS record_high,
                recorded_at AS record_high_at
            FROM public.trips_fare_observation
            ORDER BY fare_id, price DESC, recorded_at DESC
        ) p ON p.fare_id = f.id
        WHERE f.current_price IS NOT NULL
          AND p.record_high > 0
          AND f.current_price < p.record_high
          AND s.departure_date >= %s
          AND (%s = '' OR s.regions ? %s)
          AND (%s = '' OR LOWER(f.cabin_category) = %s)
        ORDER BY drop_pct ASC
        LIMIT 50;
    """

    cabin_labels = {
        "inside": "Inside",
        "outside": "Ocean View",
        "balcony": "Balcony",
        "suite": "Suite",
    }

    with connection.cursor() as cursor:
        cursor.execute(sql, [today, destination_filter, destination_filter, cabin_filter, cabin_filter])
        columns = [col[0] for col in cursor.description]
        drops = []
        for raw_row in cursor.fetchall():
            row = dict(zip(columns, raw_row))
            source_curr = row.get("currency") or "GBP"

            cur_raw = _to_decimal(row.get("current_price"))
            high_raw = _to_decimal(row.get("record_high"))
            pct = _to_decimal(row.get("drop_pct"))

            # Convert prices to user's preferred currency
            cur_converted = convert_price(cur_raw, from_currency=source_curr, to_currency=target_currency) if cur_raw is not None else None
            high_converted = convert_price(high_raw, from_currency=source_curr, to_currency=target_currency) if high_raw is not None else None

            row["current_price"] = cur_converted
            row["record_high"] = high_converted
            row["historical_median"] = high_converted  # Alias for template compatibility
            row["currency"] = target_currency
            row["currency_symbol"] = currency_symbol
            row["get_cabin_category_display"] = cabin_labels.get(
                (row.get("cabin_category") or "").lower(), row.get("cabin_category")
            )
            row["savings"] = (
                (high_converted - cur_converted).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if cur_converted is not None and high_converted is not None
                else None
            )
            row["discount_pct"] = (
                abs(pct).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if pct is not None
                else None
            )

            # Nested structure so your template works without changing {{ fare.sailing.* }} tags
            row["sailing"] = {
                "id": row["sailing_id"],
                "itinerary_name": row["itinerary_name"],
                "nights": row["nights"],
                "departure_date": row["departure_date"],
                "destination_raw": row["destination_raw"],
                "ship": {"name": row["ship_name"]},
                "cruise_line": {"name": row["cruise_line_name"]},
            }
            drops.append(row)

    return render(request, "trips/price_drop.html", {
        "drops": drops,
        "destinations": destinations,
        "selected_destination": destination_filter,
        "selected_cabin": cabin_filter,
        "target_currency": target_currency,
        "currency_symbol": currency_symbol,
    })
