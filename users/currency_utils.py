from decimal import Decimal, ROUND_HALF_UP
from .models import UserCruisePreference
from .yahoo_currency import get_yahoo_currencies

CURRENCY_SYMBOLS = {
    "USD": "$",
    "HKD": "HK$",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
    "SGD": "S$",
    "AUD": "A$",
    "CAD": "CA$",
    "CHF": "CHF ",
    "CNY": "¥",
    "NZD": "NZ$",
    "KRW": "₩",
    "THB": "฿",
    "MYR": "RM",
    "TWD": "NT$",
    "PLN": "zł",
    "ARS": "ARS$",
    "PEN": "S/",
}

# Fallback rates: value of 1 unit of <CODE> in USD (used if Yahoo Finance is unreachable)
FALLBACK_USD_RATES = {
    "USD": Decimal("1.00"),
    "HKD": Decimal("0.128"),
    "EUR": Decimal("1.08"),
    "GBP": Decimal("1.27"),
    "JPY": Decimal("0.0067"),
    "SGD": Decimal("0.74"),
    "AUD": Decimal("0.65"),
    "CAD": Decimal("0.72"),
    "CHF": Decimal("1.13"),
    "CNY": Decimal("0.138"),
    "NZD": Decimal("0.60"),
    "KRW": Decimal("0.00072"),
    "THB": Decimal("0.029"),
    "MYR": Decimal("0.22"),
    "TWD": Decimal("0.031"),
    "PLN": Decimal("0.25"),
    "ARS": Decimal("0.00095"),
    "PEN": Decimal("0.265"),
}


def get_usd_rates():
    """Returns a dict mapping currency code -> value of 1 unit in USD."""
    rates = dict(FALLBACK_USD_RATES)
    for item in get_yahoo_currencies():
        code = item.get("code")
        usd_rate = item.get("usd_rate")
        if code and usd_rate is not None:
            rates[code] = Decimal(str(usd_rate))
    return rates


def get_user_currency(request):
    """Returns the logged-in user's saved currency code, defaulting to GBP."""
    if request and getattr(request, "user", None) and request.user.is_authenticated:
        prefs = UserCruisePreference.objects.filter(user=request.user).only("currency").first()
        if prefs and prefs.currency:
            return prefs.currency.upper()
    return "GBP"


def convert_price(amount, from_currency="GBP", to_currency="GBP"):
    """Converts `amount` from `from_currency` to `to_currency`."""
    if amount is None:
        return None

    amount_dec = amount if isinstance(amount, Decimal) else Decimal(str(amount))
    from_code = (from_currency or "GBP").upper()
    to_code = (to_currency or "GBP").upper()

    if from_code == to_code:
        return amount_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    rates = get_usd_rates()
    from_rate = rates.get(from_code, Decimal("1.00"))
    to_rate = rates.get(to_code, Decimal("1.00"))

    usd_value = amount_dec * from_rate
    converted = usd_value / to_rate
    return converted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


