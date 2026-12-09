from django.contrib import messages
from django.shortcuts import render, redirect

# Create your views here.
SAMPLE_VOYAGES = {
    1: {
        'id': 1,
        'line': 'Royal Caribbean',
        'ship': 'Symphony of the Seas',
        'title': '7-Night Eastern Caribbean & Perfect Day',
        'dates': 'Mar 15 – 22, 2027',
        'nights': 7,
        'route': 'Miami, FL → Miami, FL',
        'ports': 'Perfect Day at CocoCay, St. Thomas, St. Maarten',
        'interior': '$649',
        'oceanview': '$799',
        'balcony': '$1,049',
        'suite': '$1,899',
        'record_high': '$1,459',
        'drop_pct': '-28.1%',
        'ship_stats': '228,081 GT · 5,518 Guests',
    },
    2: {
        'id': 2,
        'line': 'Celebrity Cruises',
        'ship': 'Celebrity Equinox',
        'title': '14-Night Argentina & Antarctica Scenic',
        'dates': 'Jan 18 – Feb 1, 2028',
        'nights': 14,
        'route': 'Buenos Aires → Buenos Aires',
        'ports': 'Ushuaia, Cape Horn, Schollart Channel, Paradise Bay, Montevideo',
        'interior': '$1,599',
        'oceanview': '$1,749',
        'balcony': '$1,899',
        'suite': '$3,499',
        'record_high': '$2,620',
        'drop_pct': '-27.5%',
        'ship_stats': '121,878 GT · 2,850 Guests',
    },
    3: {
        'id': 3,
        'line': 'Carnival Cruise Line',
        'ship': 'Carnival Mardi Gras',
        'title': '5-Night Bahamas Sunshine Getaway',
        'dates': 'Apr 3 – 8, 2027',
        'nights': 5,
        'route': 'Port Canaveral → Port Canaveral',
        'ports': 'Nassau, Celebration Key',
        'interior': '$389',
        'oceanview': '$499',
        'balcony': '$649',
        'suite': '$1,199',
        'record_high': '$529',
        'drop_pct': '-26.5%',
        'ship_stats': '181,808 GT · 5,282 Guests',
    },
    4: {
        'id': 4,
        'line': 'Norwegian (NCL)',
        'ship': 'Norwegian Prima',
        'title': '10-Night Mediterranean & Greek Isles',
        'dates': 'May 12 – 22, 2027',
        'nights': 10,
        'route': 'Barcelona → Rome (Civitavecchia)',
        'ports': 'Marseille, Florence/Pisa, Naples, Santorini, Mykonos',
        'interior': '$1,299',
        'oceanview': '$1,499',
        'balcony': '$1,899',
        'suite': '$2,999',
        'record_high': '$1,749',
        'drop_pct': '-25.7%',
        'ship_stats': '143,535 GT · 3,099 Guests',
    },
}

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

def results(request):
    return render(request, 'tracker/results.html')

def compare(request):
    raw_ids = request.GET.get('ids', '1,2,3')
    selected_ids = []
    for item in raw_ids.split(','):
        if item.strip().isdigit():
            vid = int(item.strip())
            if vid in SAMPLE_VOYAGES and vid not in selected_ids:
                selected_ids.append(vid)
    selected_ids = selected_ids[:3] or [1, 2, 3]
    voyages = [SAMPLE_VOYAGES[vid] for vid in selected_ids]
    return render(request, 'tracker/compare.html', {'voyages': voyages})

def detail(request, cruise_id):
    return render(request, 'tracker/detail.html', {'cruise_id': cruise_id})


def about(request):
    return render(request, 'tracker/about.html')

def contact(request):
    return render(request, 'tracker/contact.html')

def terms(request):
    return render(request, 'tracker/terms.html')

def policies(request):
    return render(request, 'tracker/policies.html')











