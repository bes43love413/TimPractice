"""Unicode-aware catalog search and stable title ordering."""
import re
from unicodedata import normalize

from django.db import connections
from django.db.models import F, Q
from django.db.models.functions import Collate, Lower

from .direction_matching import catalogue_direction_terms


MAX_TERMS = 32
TEXT_FIELDS = (
    "title", "organization__name", "organization__district", "organization__city",
    "organization__description", "direction", "skills", "requirements", "reference__summary",
)


def title_key(value):
    folded = normalize("NFC", value).casefold().replace("ё", "е")
    return tuple((1, int(part)) if part.isdecimal() else (0, part)
                 for part in re.split(r"(\d+)", folded))


def compare_titles(left, right):
    left_key, right_key = title_key(left), title_key(right)
    return (left_key > right_key) - (left_key < right_key)


def configure_catalog_collation(sender, connection, **kwargs):
    if connection.vendor == "sqlite":
        connection.connection.create_collation("timpractice_catalog_title", compare_titles)


def literal_pattern(value):
    # SQLite's ordinary LIKE case folding is ASCII-only. Django's iregex
    # uses Unicode case-insensitive matching. Escape every user character;
    # the only intentional alternatives are Russian е/ё.
    folded = normalize("NFC", value).lower()
    return "".join("[её]" if letter in "её" else re.escape(letter) for letter in folded)


def search_terms(value):
    return list(dict.fromkeys(normalize("NFC", word).casefold().replace("ё", "е")
                              for word in re.split(r"[\s,]+", value.strip()) if word))


def apply_terms(queryset, terms):
    for word in terms:
        pattern = literal_pattern(word)
        condition = Q()
        for field in TEXT_FIELDS:
            condition |= Q(**{field + "__iregex": pattern})
        queryset = queryset.filter(condition)
    return queryset


def apply_facets(queryset, options):
    for key, field in (("direction", "direction"), ("district", "organization__district"),
                       ("city", "organization__city")):
        if key not in options:
            continue
        if key == "direction":
            terms = catalogue_direction_terms(options[key])
            patterns = [r"\s+".join(literal_pattern(part) for part in term.split()) for term in terms]
            pattern = r"^\s*(?:" + "|".join(patterns) + r")\s*$"
        else:
            pattern = r"^\s*" + literal_pattern(options[key]) + r"\s*$"
        queryset = queryset.filter(**{field + "__iregex": pattern})
    return queryset


def sort_catalog(queryset, order):
    if order == "title":
        title = (Collate("title", "timpractice_catalog_title")
                 if connections[queryset.db].vendor == "sqlite" else Lower("title"))
        return queryset.order_by(title.asc(), "id")
    if order == "payment":
        return queryset.order_by(F("stipend_rub").desc(nulls_last=True), "id")
    if order == "rating":
        return queryset.order_by(F("average_rating").desc(nulls_last=True), "-review_count", "id")
    return queryset.order_by("id")


def facet_values(queryset):
    values = {"direction": set(), "district": set(), "city": set()}
    # A single query of three narrow columns, without loading every card.
    for row in queryset.order_by().values_list(
        "direction", "organization__district", "organization__city"
    ).distinct():
        for key, value in zip(values, row):
            if value and value.strip():
                values[key].add(value.strip())
    return {key: sorted(items, key=lambda value: (title_key(value), value))
            for key, items in values.items()}
