from rest_framework import serializers
from .models import Organization, Placement


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "district", "description"]


class PlacementSerializer(serializers.ModelSerializer):
    organization = OrganizationSerializer(read_only=True)
    format_label = serializers.CharField(source="get_work_format_display", read_only=True)

    class Meta:
        model = Placement
        fields = ["id", "organization", "title", "direction", "min_course",
                  "work_format", "format_label", "skills", "stipend_rub"]
