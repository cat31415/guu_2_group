from decimal import Decimal, InvalidOperation
from django import template

register = template.Library()

@register.filter
def money(value):
    try:
        return f'{Decimal(value):,.2f}'.replace(',', '\u00a0').replace('.', ',')
    except (TypeError, InvalidOperation):
        return '—'

@register.filter
def compact(value):
    try:
        value = Decimal(value)
        return f'{value:,.0f}'.replace(',', '\u00a0')
    except (TypeError, InvalidOperation):
        return '—'

@register.filter
def initials(user):
    name = user.get_full_name() or user.username
    return ''.join(s[0] for s in name.split()[:2]).upper()
