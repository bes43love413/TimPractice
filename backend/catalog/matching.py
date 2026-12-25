"""Объяснимый подбор по открытым условиям места и предпочтениям студента."""
import re
from fractions import Fraction
from django.core.exceptions import ValidationError as DjangoValidationError

from django.db.models import Q
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Placement
from .direction_matching import related_direction
from .preferences import canonical, normalize_labels
from .serializers import PlacementSerializer


# Вес имеет смысл только в отношении других критериев, указанных студентом.
CRITERIA = {
    'direction': ('Направление', 40),
    'skills': ('Навыки', 30),
    'work_format': ('Формат', 20),
    'min_stipend_rub': ('Оплата', 10),
    'interests': ('Интересы', 20),
}


def skill_names(parts):
    # Одна запись на навык, оставляем читаемое написание для объяснения.
    return {canonical(part): part.strip() for part in parts if part.strip()}


class Preferences(serializers.Serializer):
    course = serializers.RegexField(r'\A[1-6]\Z', trim_whitespace=False,
                                   error_messages={'invalid': 'Укажите курс целым числом от 1 до 6.'})
    direction = serializers.CharField(max_length=120, required=False)
    skills = serializers.CharField(max_length=500, required=False)
    interests = serializers.CharField(max_length=500, required=False)
    work_format = serializers.ChoiceField(choices=Placement.Format.choices, required=False)
    min_stipend_rub = serializers.RegexField(r'\A[0-9]{1,10}\Z', required=False, trim_whitespace=False,
        error_messages={'invalid': 'Укажите целую сумму в рублях от 0 до 2147483647.'})

    def validate_course(self, value):
        return int(value)

    def validate_min_stipend_rub(self, value):
        amount = int(value)
        if amount > 2_147_483_647:
            raise serializers.ValidationError('Максимальная сумма: 2147483647 ₽.')
        return amount

    def validate_skills(self, value):
        try:
            return normalize_labels(value.split(','))
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_interests(self, value):
        try:
            return normalize_labels(value.split(','))
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def to_internal_value(self, data):
        errors = {}
        for key in data:
            if key not in self.fields:
                errors[key] = ['Неизвестный параметр.']
            elif len(data.getlist(key)) != 1:
                errors[key] = ['Один параметр нельзя указывать несколько раз.']
            elif not data[key].strip():
                errors[key] = ['Не передавайте пустое значение.']
        if errors:
            raise serializers.ValidationError(errors)
        return super().to_internal_value(data)


def assess(key, pref, place):
    if key == 'skills':
        wanted = skill_names(place.skills.split(','))
        if not wanted:
            return 'unknown', 0, 'У места не указаны требования к навыкам.'
        provided = {canonical(item) for item in pref}
        found = [label for token, label in wanted.items() if token in provided]
        missing = [label for token, label in wanted.items() if token not in provided]
        portion = Fraction(len(found), len(wanted))
        status = 'matched' if portion == 1 else 'partial' if portion else 'unmatched'
        caption = 'Совпало тем из источника' if getattr(place, 'reference', None) else 'Совпало навыков'
        detail = f'{caption}: {len(found)} из {len(wanted)}.'
        if found:
            detail += ' Совпали: ' + ', '.join(found) + '.'
        if missing:
            detail += ' Не совпали: ' + ', '.join(missing) + '.'
        return status, portion, detail
    if key == 'interests':
        wanted = skill_names(pref)
        reference = getattr(place, 'reference', None)
        specific = [place.direction, place.skills, place.requirements,
                    reference.summary if reference else '']
        fields = [canonical(value) for value in [place.title, *specific] if value and canonical(value)]
        found = [label for token, label in wanted.items()
                 if any(re.search(r'(?<!\w)' + re.escape(token) + r'(?!\w)', value) for value in fields)]
        if not found and not any(value and canonical(value) for value in specific):
            return 'unknown', 0, 'У места нет подробных тем и условий для сопоставления интересов.'
        missing = [label for label in wanted.values() if label not in found]
        portion = Fraction(len(found), len(wanted))
        detail = f'Совпало интересов: {len(found)} из {len(wanted)}.'
        if found:
            detail += ' Совпали: ' + ', '.join(found) + '.'
        if missing:
            detail += ' Не найдены среди описанных тем: ' + ', '.join(missing) + '.'
        return ('matched' if portion == 1 else 'partial' if portion else 'unmatched'), portion, detail
    if key == 'min_stipend_rub':
        if place.stipend_rub is None:
            return 'unknown', 0, 'Организация не указала сумму оплаты.'
        ok = place.stipend_rub >= pref
        detail = f'Предложено {place.stipend_rub} ₽/мес.; запрошено не менее {pref} ₽/мес.'
    elif key == 'work_format':
        if place.work_format not in Placement.Format.values:
            return 'unknown', 0, 'Формат работы не указан.'
        ok = pref == place.work_format
        detail = f'У места: {place.get_work_format_display()}. В анкете: {Placement.Format(pref).label}.'
    else:
        if not canonical(place.direction):
            return 'unknown', 0, 'Направление места не указано.'
        exact = canonical(pref) == canonical(place.direction)
        related = not exact and related_direction(pref, place.direction)
        ok = exact or related
        detail = f'У места: {place.direction}. В анкете: {pref}.'
        if related:
            detail += ' Тема места соответствует направлению подготовки по профилям РГАУ-МСХА; это не подтверждение открытого приёма.'
    return ('matched' if ok else 'unmatched'), int(ok), detail


def match(place, prefs):
    earned, possible, reasons = Fraction(0), 0, []
    for key, (label, weight) in CRITERIA.items():
        if key not in prefs:
            continue
        status, portion, explanation = assess(key, prefs[key], place)
        earned += weight * portion
        possible += weight
        reasons.append(dict(key=key, label=label, weight=weight, status=status, explanation=explanation))
    # Округление до целого процента, половина вверх. Нет пожеланий — нет оценки.
    percent = int(100 * earned / possible + Fraction(1, 2)) if possible else None
    return {'placement': PlacementSerializer(place).data, 'score_percent': percent, 'criteria': reasons}


def match_catalog(prefs):
    course = prefs['course']
    eligible = Placement.objects.public().select_related('organization', 'reference').filter(
        Q(min_course__lte=course) | Q(min_course__isnull=True, reference__isnull=False))
    available, references = [], []
    for place in eligible:
        if place.card_type == "reference":
            # Historical references remain visible, never become available placements.
            references.append(match(place, prefs))
        elif place.can_apply:
            available.append(match(place, prefs))
        # Unconfirmed, expired, closed and unknown non-reference places are not recommendations.
    for group in (available, references):
        group.sort(key=lambda result: (-(result['score_percent'] or 0), result['placement']['id']))
    results = available + references
    return {'eligible_count': len(results),
            'excluded_by_course': Placement.objects.public().filter(min_course__gt=course).count(),
            'results': results}


class PlacementMatches(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        prefs = Preferences(data=request.query_params)
        prefs.is_valid(raise_exception=True)
        return Response(match_catalog(prefs.validated_data), headers={'Cache-Control': 'no-store'})
