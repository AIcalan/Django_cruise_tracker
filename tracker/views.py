from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Count, Min, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from users.currency_utils import CURRENCY_SYMBOLS, convert_price, get_user_currency
from users.decorators import pro_required
from users.models import Booking, PriceAlert

from .models import CruiseLine, Fare, ItineraryDay, Port, Sailing




def index(request):
    today = date.today()

    # 1. Total upcoming sailings count for the hero pill
    upcoming_sailings_count = Sailing.objects.filter(departure_date__gte=today).count()

    # 2. Active cruise lines ordered by name (uses CruiseLine.slug & CruiseLine.name)
    cruise_lines = CruiseLine.objects.order_by("name")

    # 3. Departure ports that actually have upcoming sailings
    departure_ports = (
        Port.objects.filter(departing_sailings__departure_date__gte=today)
        .distinct()
        .order_by("name")
    )

    # 4. Distinct regions from Sailing.regions JSONField (or fallback to destination_raw)
    regions_set = set()
    for regions_list in Sailing.objects.filter(departure_date__gte=today).values_list("regions", flat=True):
        if isinstance(regions_list, list):
            for r in regions_list:
                if r:
                    regions_set.add(r)

    # Format slugs like "northern-europe" -> ("northern-europe", "Northern Europe")
    destinations = sorted(
        [(r, r.replace("-", " ").title()) for r in regions_set],
        key=lambda x: x[1],
    )

    context = {
        "upcoming_sailings_count": upcoming_sailings_count,
        "cruise_lines": cruise_lines,
        "departure_ports": departure_ports,
        "destinations": destinations,
    }
    return render(request, "tracker/index.html", context)




def results(request):
    today = date.today()
    # qs = (
    #     #Sailing.objects.filter(departure_date__gte=today)
    #     Sailing.objects.all()
    #     .select_related("cruise_line", "ship", "departure_port", "end_port")
    #     .prefetch_related("fares", "ports")
    # )
    qs = (
        Sailing.objects.all()
        .select_related("cruise_line", "ship", "departure_port", "end_port")
        .prefetch_related("fares", "ports")
    )

    # 1. Search Bar Filters (from index.html)
    departure = request.GET.get("departure", "").strip()
    arrival = request.GET.get("arrival", "").strip()
    dep_month = request.GET.get("date", "").strip()  # YYYY-MM
    line_param = request.GET.get("line", "").strip()
    ship_query = request.GET.get("ship", "").strip()

    if departure:
        qs = qs.filter(departure_port__name__icontains=departure)

    if arrival:
        # Match region slug, raw destination, or a port of call
        qs = qs.filter(
            Q(regions__contains=[arrival])
            | Q(destination_raw__icontains=arrival)
            | Q(ports__name__icontains=arrival)
        )

    if dep_month and "-" in dep_month:
        try:
            year_str, month_str = dep_month.split("-", 1)
            qs = qs.filter(departure_date__year=int(year_str), departure_date__month=int(month_str))
        except ValueError:
            pass

    if ship_query:
        qs = qs.filter(ship__name__icontains=ship_query)

    # 2. Sidebar Multi-Select Filters (falls back to top-bar `line` param)
    selected_lines = request.GET.getlist("lines")
    if not selected_lines and line_param:
        selected_lines = [line_param]
    if selected_lines:
        qs = qs.filter(cruise_line__slug__in=selected_lines)

    selected_cabins = request.GET.getlist("cabins")
    if selected_cabins:
        qs = qs.filter(
            fares__cabin_category__in=selected_cabins,
            fares__current_price__isnull=False,
        )

    selected_prices = request.GET.getlist("price")
    if selected_prices:
        price_q = Q()
        for bucket in selected_prices:
            if bucket == "under_500":
                price_q |= Q(fares__current_price__lt=500)
            elif bucket == "500_1000":
                price_q |= Q(fares__current_price__gte=500, fares__current_price__lte=1000)
            elif bucket == "1000_2000":
                price_q |= Q(fares__current_price__gt=1000, fares__current_price__lte=2000)
            elif bucket == "2000_plus":
                price_q |= Q(fares__current_price__gt=2000)
        qs = qs.filter(price_q, fares__current_price__isnull=False)

    # Annotate minimum current fare per sailing for sorting & display
    qs = qs.annotate(
        min_price=Min("fares__current_price", filter=Q(fares__current_price__isnull=False))
    ).distinct()

    # 3. Sorting
    sort_by = request.GET.get("sort", "date")
    if sort_by == "price_asc":
        qs = qs.order_by("min_price", "departure_date")
    elif sort_by == "price_desc":
        qs = qs.order_by("-min_price", "departure_date")
    elif sort_by == "nights":
        qs = qs.order_by("nights", "departure_date")
    else:
        qs = qs.order_by("departure_date", "min_price")

    # 4. Paginate (20 voyages per page)
    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    # 5. Enrich each sailing on the current page with per-category lowest fares
    currency_symbols = {"GBP": "£", "USD": "$", "EUR": "€"}
    for sailing in page_obj:
        cat_prices = {}
        currency_code = "GBP"
        for fare in sailing.fares.all():
            if fare.current_price is None:
                continue
            currency_code = fare.currency
            cat = fare.cabin_category.lower()
            if cat not in cat_prices or fare.current_price < cat_prices[cat]:
                cat_prices[cat] = fare.current_price

        sailing.cabin_prices = {
            "inside": cat_prices.get("inside"),
            "outside": cat_prices.get("outside"),
            "balcony": cat_prices.get("balcony"),
            "suite": cat_prices.get("suite"),
        }
        sailing.currency_code = currency_code
        sailing.currency_symbol = currency_symbols.get(currency_code, f"{currency_code} ")


    # Preserve query params across pagination links
    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "page_obj": page_obj,
        "total_results": paginator.count,
        "cruise_lines": CruiseLine.objects.order_by("name"),
        "selected_lines": selected_lines,
        "selected_cabins": selected_cabins,
        "selected_prices": selected_prices,
        "sort_by": sort_by,
        "query_string": query_params.urlencode(),
    }
    return render(request, "tracker/results.html", context)



def compare(request):
    raw_ids = request.GET.get("ids", "")
    selected_ids = []
    for item in raw_ids.split(","):
        if item.strip().isdigit():
            vid = int(item.strip())
            if vid not in selected_ids:
                selected_ids.append(vid)

    selected_ids = selected_ids[:3]

    base_qs = (
        Sailing.objects.select_related("cruise_line", "ship", "departure_port", "end_port")
        .prefetch_related("fares", "ports")
    )

    if selected_ids:
        sailings_qs = base_qs.filter(id__in=selected_ids)
        sailings_by_id = {s.id: s for s in sailings_qs}
        voyages = [sailings_by_id[vid] for vid in selected_ids if vid in sailings_by_id]
    else:
        # Fallback if user visits /compare/ directly without selecting checkboxes
        voyages = list(base_qs.order_by("departure_date")[:3])

    # Batch-fetch record-high prices from trips_fare_observation for all fares on these voyages
    all_fare_ids = [
        fare.id
        for s in voyages
        for fare in s.fares.all()
        if fare.current_price is not None
    ]
    peak_by_fare = {}
    if all_fare_ids:
        with connection.cursor() as cur:
            cur.execute(
                """
                SELECT fare_id, MAX(price)
                FROM trips_fare_observation
                WHERE fare_id = ANY(%s)
                GROUP BY fare_id;
                """,
                [all_fare_ids],
            )
            peak_by_fare = {row[0]: float(row[1]) for row in cur.fetchall()}

    currency_symbols = {"GBP": "£", "USD": "$", "EUR": "€"}

    for sailing in voyages:
        cat_fares = {}
        currency_code = "GBP"
        for fare in sailing.fares.all():
            if fare.current_price is None:
                continue
            currency_code = fare.currency
            cat = fare.cabin_category.lower()
            if cat not in cat_fares or fare.current_price < cat_fares[cat].current_price:
                cat_fares[cat] = fare

        sym = currency_symbols.get(currency_code, f"{currency_code} ")
        sailing.currency_code = currency_code
        sailing.currency_symbol = sym
        sailing.cabin_prices = {
            "inside": cat_fares["inside"].current_price if "inside" in cat_fares else None,
            "outside": cat_fares["outside"].current_price if "outside" in cat_fares else None,
            "balcony": cat_fares["balcony"].current_price if "balcony" in cat_fares else None,
            "suite": cat_fares["suite"].current_price if "suite" in cat_fares else None,
        }

        # Featured fare for peak comparison (prefer Balcony, fallback to lowest fare)
        featured = cat_fares.get("balcony") or (
            min(cat_fares.values(), key=lambda f: f.current_price) if cat_fares else None
        )
        sailing.record_high = None
        sailing.drop_pct = 0
        if featured:
            current_val = float(featured.current_price)
            peak_val = peak_by_fare.get(featured.id, current_val)
            sailing.record_high = peak_val
            if peak_val > current_val:
                sailing.drop_pct = round(((peak_val - current_val) / peak_val) * 100, 1)

        # Ports list string
        port_names = [p.name for p in sailing.ports.all()]
        sailing.ports_display = ", ".join(port_names) if port_names else "TBA"

        # Ship specs string
        specs = []
        if sailing.ship.gross_tonnage:
            specs.append(f"{sailing.ship.gross_tonnage:,} GT")
        if sailing.ship.passengers_double:
            specs.append(f"{sailing.ship.passengers_double:,} guests")
        if sailing.ship.entered_service:
            specs.append(f"Built {sailing.ship.entered_service}")
        sailing.ship_stats_display = " · ".join(specs) if specs else "Specs unavailable"

    return render(request, "tracker/compare.html", {"voyages": voyages})




def about(request):
    return render(request, 'tracker/about.html')

def contact(request):
    return render(request, 'tracker/contact.html')

def terms(request):
    return render(request, 'tracker/terms.html')

def policies(request):
    return render(request, 'tracker/policies.html')




CABIN_COLORS = {
    "inside": "#008cb0",    # Ocean blue
    "outside": "#10b981",   # Emerald
    "balcony": "#f59e0b",   # Amber
    "suite": "#ff6b55",     # Coral
}

def sailing_detail(request, sailing_id):
    sailing = get_object_or_404(
        Sailing.objects.select_related(
            "cruise_line", "ship", "departure_port", "end_port"
        ).prefetch_related("ports", "days__ports"),
        pk=sailing_id,
    )

    # 1. Fetch all non-null cabin fares for this sailing
    fares = list(
        sailing.fares.filter(current_price__isnull=False).order_by("current_price")
    )
    starting_fare = fares[0] if fares else None

    # Group lowest fare per cabin category
    category_order = ["inside", "outside", "balcony", "suite"]
    fares_by_category = {}
    for fare in fares:
        cat = fare.cabin_category.lower()
        if cat not in fares_by_category or fare.current_price < fares_by_category[cat].current_price:
            fares_by_category[cat] = fare

    ordered_fares = [
        fares_by_category[cat] for cat in category_order if cat in fares_by_category
    ] + [
        f for cat, f in fares_by_category.items() if cat not in category_order
    ]

    # Featured fare for the hero drop badge (prefer Balcony, fallback to lowest fare)
    featured_fare = fares_by_category.get("balcony") or starting_fare

    # 2. Fetch historical price observations for ALL available cabin categories
    target_currency = get_user_currency(request)
    currency_symbol = CURRENCY_SYMBOLS.get(target_currency, f"{target_currency} ")

    chart_labels = []
    cabin_datasets = []
    record_high = None
    featured_current_price = None
    drop_pct = 0
    savings_amount = 0

    if ordered_fares:
        fare_by_id = {f.id: f for f in ordered_fares}
        fare_ids = list(fare_by_id.keys())

        with connection.cursor() as cur:
            cur.execute(
                """
                SELECT fare_id, DATE(recorded_at) AS obs_date, MIN(price) AS min_price
                FROM trips_fare_observation
                WHERE fare_id = ANY(%s)
                GROUP BY fare_id, DATE(recorded_at)
                ORDER BY obs_date ASC;
                """,
                [fare_ids],
            )
            obs_rows = cur.fetchall()

        all_dates = sorted({row[1] for row in obs_rows})
        obs_by_fare = defaultdict(dict)  # {fare_id: {date_obj: converted_price}}

        for f_id, obs_date, min_price in obs_rows:
            fare_obj = fare_by_id[f_id]
            src_curr = fare_obj.currency or "GBP"
            obs_by_fare[f_id][obs_date] = float(
                convert_price(min_price, from_currency=src_curr, to_currency=target_currency)
            )

        if all_dates:
            chart_labels = [d.strftime("%b %d, %Y") for d in all_dates]
            for fare in ordered_fares:
                cat = fare.cabin_category.lower()
                color = CABIN_COLORS.get(cat, "#00afd7")
                series = [obs_by_fare[fare.id].get(d) for d in all_dates]
                cabin_datasets.append({
                    "label": f"{fare.get_cabin_category_display()} ({fare.grade_name})",
                    "data": series,
                    "borderColor": color,
                    "backgroundColor": color,
                    "borderWidth": 2.5,
                    "fill": False,
                    "tension": 0.3,
                    "pointRadius": 4,
                    "spanGaps": True,
                })
        else:
            # Fallback when no historical rows exist yet: show current fare per cabin
            chart_labels = ["Current Fare"]
            for fare in ordered_fares:
                cat = fare.cabin_category.lower()
                color = CABIN_COLORS.get(cat, "#00afd7")
                curr_val = float(
                    convert_price(
                        fare.current_price,
                        from_currency=fare.currency or "GBP",
                        to_currency=target_currency,
                    )
                )
                cabin_datasets.append({
                    "label": f"{fare.get_cabin_category_display()} ({fare.grade_name})",
                    "data": [curr_val],
                    "borderColor": color,
                    "backgroundColor": color,
                    "borderWidth": 2,
                    "borderRadius": 8,
                    "barPercentage": 0.55,
                })

        # Keep hero "-X% FROM RECORD HIGH" badge calculation for featured_fare
        if featured_fare:
            featured_src = featured_fare.currency or "GBP"
            featured_current_price = float(
                convert_price(featured_fare.current_price, from_currency=featured_src, to_currency=target_currency)
            )
            featured_history = list(obs_by_fare[featured_fare.id].values())
            record_high = max(featured_history) if featured_history else featured_current_price
            if record_high and record_high > featured_current_price:
                savings_amount = round(record_high - featured_current_price, 2)
                drop_pct = round((savings_amount / record_high) * 100, 1)

    # 3. Build Day-by-Day Itinerary via sailing.days (related_name="days")
    itinerary_days = []
    for day in sailing.days.all():
        day_date = sailing.departure_date + timedelta(days=day.day_number - 1)
        port_names = [p.name for p in day.ports.all()]
        itinerary_days.append({
            "day_number": day.day_number,
            "date": day_date,
            "ports": port_names,
            "is_sea_day": len(port_names) == 0,
        })

    context = {
        "sailing": sailing,
        "starting_fare": starting_fare,
        "ordered_fares": ordered_fares,
        "featured_fare": featured_fare,
        "featured_current_price": featured_current_price,
        "record_high": record_high,
        "drop_pct": drop_pct,
        "savings_amount": savings_amount,
        "itinerary_days": itinerary_days,
        "ports_count": sailing.ports.count(),
        "user_currency": target_currency,
        "currency_symbol": currency_symbol,
        "chart_labels_json": json.dumps(chart_labels),
        "cabin_datasets_json": json.dumps(cabin_datasets),
    }
    return render(request, "tracker/sailing_detail.html", context)
















