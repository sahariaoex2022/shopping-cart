from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def taka(value) -> str:
    """Format a numeric amount as BDT currency, e.g. '৳ 1,560' or '৳ 105.50'."""
    if value is None:
        return '৳ 0'
    amount = Decimal(str(value))
    if amount == amount.to_integral_value():
        return f'৳ {int(amount):,}'
    return f'৳ {amount:,.2f}'


@register.filter
def cover_theme(book_id) -> str:
    """Return a deterministic CSS cover theme class for a book."""
    try:
        idx = int(book_id) % 5
    except (TypeError, ValueError):
        idx = 0
    return f'cover-theme-{idx}'
