from rest_framework import serializers
from .models import Organization, Placement, PracticeReference


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "district", "description"]


class ReferenceSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = PracticeReference
        fields = ["kind", "label", "summary", "sources"]


class PlacementSerializer(serializers.ModelSerializer):
    reference = ReferenceSerializer(read_only=True, allow_null=True)
    organization = OrganizationSerializer(read_only=True)
    format_label = serializers.CharField(source="get_work_format_display", read_only=True)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if data.get("reference") is None:
            data.pop("reference", None)
        return data

    class Meta:
        model = Placement
        fields = ["id", "organization", "title", "direction", "min_course",
                  "work_format", "format_label", "skills", "stipend_rub", "reference"]
