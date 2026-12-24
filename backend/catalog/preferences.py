"""Validation and stable normalization of student preference labels."""
from unicodedata import normalize

from django.core.exceptions import ValidationError


MAX_LABELS = 20
MAX_LABEL_LENGTH = 80
MAX_LABELS_TEXT = 500


def display_text(text):
    return " ".join(normalize("NFC", text).split())


def canonical(text):
    return display_text(text).casefold().replace("ё", "е")


def normalize_labels(values):
    if not isinstance(values, list) or len(values) > MAX_LABELS:
        raise ValidationError("Укажите список из не более 20 значений.")
    labels = {}
    for value in values:
        if not isinstance(value, str):
            raise ValidationError("Каждое значение должно быть текстом.")
        label = display_text(value)
        if not label or len(label) > MAX_LABEL_LENGTH:
            raise ValidationError("Значения не должны быть пустыми и длиннее 80 символов.")
        labels.setdefault(canonical(label), label)
    result = list(labels.values())
    if len(", ".join(result)) > MAX_LABELS_TEXT:
        raise ValidationError("Суммарная длина значений — не более 500 символов.")
    return result


def validate_labels(values):
    normalize_labels(values)
