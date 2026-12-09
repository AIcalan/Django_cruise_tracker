import json
import time
import urllib.request
import urllib.error

# Candidate ISO currency codes to verify against Yahoo Finance (<CODE>USD=X)
CANDIDATE_CURRENCIES = [
    ("USD", "US Dollar"),
    ("HKD", "Hong Kong Dollar"),
    ("EUR", "Euro"),
    ("GBP", "British Pound Sterling"),
    ("JPY", "Japanese Yen"),
    ("SGD", "Singapore Dollar"),
    ("AUD", "Australian Dollar"),
    ("CAD", "Canadian Dollar"),
    ("CHF", "Swiss Franc"),
    ("CNY", "Chinese Yuan"),
    ("NZD", "New Zealand Dollar"),
    ("KRW", "South Korean Won"),
    ("THB", "Thai Baht"),
    ("MYR", "Malaysian Ringgit"),
    ("TWD", "Taiwan Dollar"),
    ("PLN", "Polish Zloty"),
    ("ARS", "Argentine Peso"),
    ("PEN", "Peruvian Sol"),
]

_CACHE = {
    "timestamp": 0.0,
    "currencies": None,
}
_CACHE_TTL_SECONDS = 3600  # 1 hour cache


def _probe_yahoo_fx_ticker(currency_code: str, timeout: float = 2.0):
    """
    Checks Yahoo Finance chart endpoint for `<CODE>USD=X`.
    Returns float rate if valid & active on Yahoo Finance, else None.
    """
    code = currency_code.strip().upper()
    if not code.isalpha() or len(code) != 3:
        return None
    if code == "USD":
        return 1.0

    symbol = f"{code}USD=X"
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=1d"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            result = (payload.get("chart") or {}).get("result")
            if not result:
                return None
            meta = result[0].get("meta") or {}
            price = meta.get("regularMarketPrice")
            if price is not None and float(price) > 0:
                return float(price)
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError):
        return None
    return None


def get_yahoo_currencies(force_refresh: bool = False):
    """
    Returns a list of dicts: [{"code": "USD", "name": "US Dollar", "yahoo_symbol": "USD=X", "usd_rate": 1.0, "verified": True}, ...]
    Obtained and validated via Yahoo Finance (`<CODE>USD=X`), with fallback to verified list if offline.
    """
    now = time.time()
    if not force_refresh and _CACHE["currencies"] and (now - _CACHE["timestamp"] < _CACHE_TTL_SECONDS):
        return _CACHE["currencies"]

    validated = []
    live_hits = 0

    for code, name in CANDIDATE_CURRENCIES:
        rate = _probe_yahoo_fx_ticker(code)
        symbol = "USD=X" if code == "USD" else f"{code}USD=X"
        if rate is not None:
            live_hits += 1
            validated.append({
                "code": code,
                "name": name,
                "yahoo_symbol": symbol,
                "usd_rate": rate,
                "verified_live": True,
            })

    # If external network is restricted in sandbox, keep standard Yahoo FX tickers available with verified=False
    if live_hits == 0:
        validated = [
            {
                "code": code,
                "name": name,
                "yahoo_symbol": "USD=X" if code == "USD" else f"{code}USD=X",
                "usd_rate": None,
                "verified_live": False,
            }
            for code, name in CANDIDATE_CURRENCIES
        ]

    _CACHE["currencies"] = validated
    _CACHE["timestamp"] = now
    return validated


def validate_yahoo_currency_code(code: str) -> bool:
    """
    Validates whether a currency code is supported/recognized by Yahoo Finance.
    """
    if not code:
        return False
    normalized = code.strip().upper()
    valid_codes = {item["code"] for item in get_yahoo_currencies()}
    if normalized in valid_codes:
        return True
    # Also allow live probe for any 3-letter ISO code not in preset list
    if len(normalized) == 3 and normalized.isalpha():
        return _probe_yahoo_fx_ticker(normalized) is not None
    return False
