from django import template
from users.currency_utils import CURRENCY_SYMBOLS, convert_price

register = template.Library()


@register.simple_tag(takes_context=True)
def display_price(context, amount, source_currency="GBP"):
    if amount is None:
        return "—"
    target_currency = context.get("user_currency", "GBP")
    converted = convert_price(amount, from_currency=source_currency, to_currency=target_currency)
    symbol = CURRENCY_SYMBOLS.get(target_currency, f"{target_currency} ")
    return f"{symbol}{converted:,.0f}"


@register.simple_tag(takes_context=True)
def raw_converted_price(context, amount, source_currency="GBP"):
    """Returns a plain numeric string (e.g., '14250.00') for JS data attributes."""
    if amount is None:
        return "0"
    target_currency = context.get("user_currency", "GBP")
    converted = convert_price(amount, from_currency=source_currency, to_currency=target_currency)
    return f"{converted:.2f}"



@register.filter
def format_price(amount, currency_code="GBP"):
    if amount is None:
        return ""
    code = (currency_code or "GBP").upper()
    sym = CURRENCY_SYMBOLS.get(code, f"{code} ")
    converted = convert_price(amount, code)
    if converted is None:
        return f"{sym}{amount}"
    return f"{sym}{converted:,.0f}"
