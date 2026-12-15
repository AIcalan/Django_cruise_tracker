from .currency_utils import CURRENCY_SYMBOLS, get_user_currency


def user_currency_context(request):
    code = get_user_currency(request)
    return {
        "user_currency": code,
        "user_currency_symbol": CURRENCY_SYMBOLS.get(code, f"{code} "),
    }


