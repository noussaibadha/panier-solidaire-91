"""Dates longues en français pour l'attestation de don (aperçu et PDF)."""

from django import template
from django.utils import formats

register = template.Library()


@register.filter
def date_longue(value) -> str:
    """« 1er septembre 2026 », « 2 septembre 2026 » (B-02 : le premier jour du mois s'écrit 1er)."""
    if not value:
        return ""
    day = "1er" if value.day == 1 else str(value.day)
    return f"{day} {formats.date_format(value, 'F Y')}"
