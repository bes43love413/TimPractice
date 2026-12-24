from django.contrib import admin

from .models import Organization, Placement, PracticeReference
from .roles import CURATOR, domain_role


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "kind", "city", "district", "is_published", "website"]
    list_filter = ["kind", "is_published", "district"]
    search_fields = ["name", "city", "district", "description", "website", "placements__direction"]
    fieldsets = [
        ("Карточка организации", {"fields": ("name", "kind", "description", "city", "district", "website", "is_published")}),
        ("Источники", {"fields": ("info_source", "info_checked_on")}),
    ]


@admin.register(Placement)
class PlacementAdmin(admin.ModelAdmin):
    list_display = [
        "title", "organization", "direction", "min_course", "work_format",
        "stipend_rub", "admission_status", "accepts_application", "is_published",
    ]
    list_filter = ["organization__kind", "admission_status", "is_published", "work_format", "min_course"]
    search_fields = ["title", "organization__name", "direction", "skills", "requirements"]
    list_select_related = ["organization", "reference"]
    autocomplete_fields = ["organization"]
    readonly_fields = ["accepts_application", "current_payment"]
    fieldsets = [
        ("Место практики", {"fields": ("organization", "title", "direction", "requirements",
                                     "skills", "min_course", "work_format", "stipend_rub", "current_payment")}),
        ("Видимость и подтверждение приёма", {"fields": ("is_published", "admission_status",
                                                        "admission_source", "admission_checked_on",
                                                        "admission_valid_until", "accepts_application")}),
    ]

    @admin.display(boolean=True, description="Заявки доступны")
    def accepts_application(self, obj):
        return obj.can_apply if obj and obj.organization_id else False

    @admin.display(description="Состояние оплаты")
    def current_payment(self, obj):
        return {"unknown": "Не указана", "paid": "Оплачивается", "unpaid": "Без оплаты"}[
            obj.pay_status if obj else "unknown"]


@admin.register(PracticeReference)
class PracticeReferenceAdmin(admin.ModelAdmin):
    list_display = ["key", "placement", "kind", "checked_on"]
    list_filter = ["kind", "checked_on"]
    search_fields = ["key", "placement__title", "placement__organization__name", "summary"]
    list_select_related = ["placement", "placement__organization"]
    autocomplete_fields = ["placement"]
    fields = ["key", "placement", "kind", "summary", "sources", "checked_on"]

    # References are part of the place catalog, not user accounts or reviews.
    # Preserve the curator's existing catalog permissions without granting
    # broader permissions or changing roles in the database.
    def catalog_permission(self, request, action):
        return domain_role(request.user) == CURATOR and request.user.has_perm(f"catalog.{action}_placement")

    def has_view_permission(self, request, obj=None):
        return super().has_view_permission(request, obj) or self.catalog_permission(request, "view")

    def has_add_permission(self, request):
        return super().has_add_permission(request) or self.catalog_permission(request, "add")

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) or self.catalog_permission(request, "change")

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) or self.catalog_permission(request, "delete")
