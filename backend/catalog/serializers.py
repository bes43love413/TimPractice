from rest_framework import serializers
from .models import Organization, Placement, PracticeReference


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "district", "description", "kind", "city", "website", "info_source", "info_checked_on"]


class ReferenceSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = PracticeReference
        fields = ["kind", "label", "summary", "sources", "checked_on"]


class PlacementSerializer(serializers.ModelSerializer):
    reference = ReferenceSerializer(read_only=True, allow_null=True)
    organization = OrganizationSerializer(read_only=True)
    format_label = serializers.CharField(source="get_work_format_display", read_only=True)
    pay_status = serializers.CharField(read_only=True)
    card_type = serializers.CharField(read_only=True)
    can_apply = serializers.BooleanField(read_only=True)
    admission_label = serializers.CharField(read_only=True)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if data.get("reference") is None:
            data.pop("reference", None)
        return data

    class Meta:
        model = Placement
        fields = ["id", "organization", "title", "direction", "min_course",
                  "work_format", "format_label", "skills", "stipend_rub", "reference",
                  "requirements", "pay_status", "card_type", "can_apply", "admission_status",
                  "admission_label", "admission_source", "admission_checked_on", "admission_valid_until"]
