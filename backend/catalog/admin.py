from django.contrib import admin
from .models import Organization, Placement

@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "district"]
    search_fields = ["name", "district"]


@admin.register(Placement)
class PlacementAdmin(admin.ModelAdmin):
    list_display = ["title", "organization", "direction", "min_course", "work_format"]
    search_fields = ["title", "organization__name", "direction"]
    list_select_related = ["organization"]
    list_filter = ["work_format", "min_course"]
