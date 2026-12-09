from django.http import JsonResponse
from django.shortcuts import render,get_object_or_404
from tracker.models import Sailing
from trips.models import FareObservation

def index(request):
    return render(request, 'trips/trip.html')
    

def sailing_price_history_json(request, external_id):
    sailing = get_object_or_404(Sailing, external_id=external_id)

    observations = (
        
        FareObservation.objects
        .select_related("fare")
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

def price_drop(request):
    return render(request, 'trips/price_drop.html')


