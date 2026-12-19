"""Small helpers for templates: {% load school_extras %}."""

from django import template

register = template.Library()

GRADE_CLASS = {"A+": "g-aplus", "A": "g-a", "A-": "g-aminus", "B": "g-b", "C": "g-c", "D": "g-d", "F": "g-f"}


@register.filter
def grade_class(grade):
    """{{ "A+"|grade_class }} -> "g-aplus", for colouring grade badges."""
    return GRADE_CLASS.get(grade, "g-none")


@register.filter
def ordinal(n):
    """1 -> 1st, 2 -> 2nd, 11 -> 11th"""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


@register.filter
def get_item(mapping, key):
    return mapping.get(key) if mapping else None
