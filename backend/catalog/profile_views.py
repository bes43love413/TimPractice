"""Session-authenticated, owner-scoped student profile and saved placements."""
from urllib.parse import unquote
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .application_views import StrictObjectSerializer, StrictText
from .matching import match_catalog
from .models import FavoritePlacement, Placement, StudentProfile
from .preferences import display_text, normalize_labels
from .roles import IsStudent


class StrictInteger(serializers.IntegerField):
    def to_internal_value(self, data):
        if type(data) is not int:
            self.fail("invalid")
        return super().to_internal_value(data)


class LabelList(serializers.ListField):
    def to_internal_value(self, data):
        try:
            return normalize_labels(data)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc


class ProfileSerializer(StrictObjectSerializer):
    course = StrictInteger(min_value=1, max_value=6, allow_null=True, default=None)
    direction = StrictText(max_length=120, allow_blank=True, default="")
    skills = LabelList(default=list)
    interests = LabelList(default=list)
    work_format = serializers.ChoiceField(choices=Placement.Format.choices, allow_null=True, default=None)
    min_stipend_rub = StrictInteger(min_value=0, max_value=2**31 - 1, allow_null=True, default=None)

    def validate_direction(self, value):
        return display_text(value)


def own_profile(user):
    # A missing profile is not persisted on a read.
    return StudentProfile.objects.filter(student=user).first() or StudentProfile(student=user)


class AccountChanged(APIException):
    status_code = 409
    default_detail = "Учётная запись изменилась. Обновите страницу."


class StudentScopedView(APIView):
    permission_classes = [IsStudent]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        expected = request.headers.get("X-Student-Account")
        # This is a consistency check for stale UI tabs, never an identity
        # selector; authentication and database queries still use request.user.
        if expected is not None and unquote(expected) != request.user.get_username():
            raise AccountChanged()


@method_decorator(never_cache, name="dispatch")
class StudentProfileView(StudentScopedView):
    parser_classes = [JSONParser]

    def get(self, request):
        return Response(ProfileSerializer(own_profile(request.user)).data)

    def put(self, request):
        return self.save(request, partial=False)

    def patch(self, request):
        return self.save(request, partial=True)

    def save(self, request, partial):
        body = ProfileSerializer(data=request.data, partial=partial)
        body.is_valid(raise_exception=True)
        values = body.validated_data
        with transaction.atomic():
            if values:
                profile, _ = StudentProfile.objects.select_for_update().get_or_create(student=request.user)
                for key, value in values.items():
                    setattr(profile, key, value)
                profile.save(update_fields=list(values))
            else:
                profile = own_profile(request.user)
            data = ProfileSerializer(profile).data
        return Response(data)


@method_decorator(never_cache, name="dispatch")
class StudentFavoritesView(StudentScopedView):

    def get(self, request):
        return Response({"ids": list(FavoritePlacement.objects.filter(student=request.user)
                                     .values_list("placement_id", flat=True))})


@method_decorator(never_cache, name="dispatch")
class StudentFavoriteView(StudentScopedView):
    parser_classes = [JSONParser]

    def put(self, request, pk):
        if pk > 2**63 - 1:
            raise NotFound()
        body = StrictObjectSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        with transaction.atomic():
            place = get_object_or_404(Placement.objects.public().select_for_update().select_related("organization"),
                                      pk=pk)
            _, created = FavoritePlacement.objects.get_or_create(student=request.user, placement=place)
        return Response({"placement": pk, "saved": True},
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    def delete(self, request, pk):
        if pk > 2**63 - 1:
            raise NotFound()
        # A previously saved place may now be hidden; removal is still allowed.
        FavoritePlacement.objects.filter(student=request.user, placement_id=pk).delete()
        return Response({"placement": pk, "saved": False})


@method_decorator(never_cache, name="dispatch")
class StudentMatchesView(StudentScopedView):

    def get(self, request):
        profile = own_profile(request.user)
        if profile.course is None:
            return Response({"eligible_count": 0, "excluded_by_course": 0, "results": [],
                             "profile_complete": False, "available_count": 0, "reference_count": 0})
        prefs = {"course": profile.course}
        for key in ("direction", "skills", "interests", "work_format", "min_stipend_rub"):
            value = getattr(profile, key)
            if value is not None and value != "" and value != []:
                prefs[key] = value
        result = match_catalog(prefs)
        available = sum(row["placement"]["can_apply"] is True for row in result["results"])
        return Response({**result, "profile_complete": True,
                         "available_count": available,
                         "reference_count": result["eligible_count"] - available})
