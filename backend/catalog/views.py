from django.db.models import Avg, Count, Q
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.utils.urls import replace_query_param

from .catalog_search import MAX_TERMS, apply_facets, apply_terms, facet_values, search_terms, sort_catalog
from .models import Placement, Review
from .serializers import PlacementSerializer


DEFAULT_PAGE_SIZE = 6
MAX_PAGE_SIZE = 100
PAY_STATUSES = ("paid", "unpaid", "unknown")
SORT_ORDERS = ("catalog", "title", "payment", "rating")


class QueryInteger(serializers.IntegerField):
    def to_internal_value(self, data):
        if not isinstance(data, str) or not data.isascii() or not data.isdecimal() or len(data) > 10:
            self.fail("invalid")
        return super().to_internal_value(data)


class CatalogFilters(serializers.Serializer):
    work_format = serializers.ChoiceField(choices=Placement.Format.choices, required=False)
    format = serializers.ChoiceField(choices=("json",), required=False)
    course = QueryInteger(min_value=1, max_value=6, required=False)
    payment = serializers.ChoiceField(choices=PAY_STATUSES, required=False)
    pay_status = serializers.ChoiceField(choices=PAY_STATUSES, required=False)
    min_stipend_rub = QueryInteger(min_value=0, max_value=2**31 - 1, required=False)
    direction = serializers.CharField(max_length=120, required=False)
    district = serializers.CharField(max_length=100, required=False)
    city = serializers.CharField(max_length=120, required=False)
    q = serializers.CharField(max_length=250, allow_blank=True, required=False)
    search = serializers.CharField(max_length=250, allow_blank=True, required=False)
    sort = serializers.ChoiceField(choices=SORT_ORDERS, required=False)
    page = QueryInteger(min_value=1, max_value=2**31 - 1, required=False)
    page_size = QueryInteger(min_value=1, max_value=MAX_PAGE_SIZE, required=False)

    def to_internal_value(self, data):
        errors = {}
        for key in data:
            if key not in self.fields:
                errors[key] = "Неизвестный параметр."
            elif hasattr(data, "getlist") and len(data.getlist(key)) != 1:
                errors[key] = "Один параметр нельзя указывать несколько раз."
        if errors:
            raise serializers.ValidationError(errors)
        return super().to_internal_value(data)

    def validate(self, values):
        if ("payment" in values and "pay_status" in values
                and values["payment"] != values["pay_status"]):
            raise serializers.ValidationError({"pay_status": "Типы оплаты не должны противоречить друг другу."})
        if "q" in values and "search" in values and values["q"] != values["search"]:
            raise serializers.ValidationError({"q": "Укажите только один поисковый запрос."})
        words = search_terms(values.get("q", values.get("search", "")))
        if len(words) > MAX_TERMS:
            raise serializers.ValidationError({"q": f"Укажите не более {MAX_TERMS} разных слов."})
        values["search_terms"] = words
        return values


def base_catalog(options):
    places = Placement.objects.public()
    if "work_format" in options:
        places = places.filter(work_format=options["work_format"])
    if "course" in options:
        places = places.filter(min_course__lte=options["course"])
    payment = options.get("pay_status", options.get("payment"))
    if payment:
        pay_filters = {"paid": {"stipend_rub__gt": 0}, "unpaid": {"stipend_rub": 0},
                       "unknown": {"stipend_rub__isnull": True}}
        places = places.filter(**pay_filters[payment])
    if "min_stipend_rub" in options:
        places = places.filter(stipend_rub__gte=options["min_stipend_rub"])
    return places


class CatalogPlacementSerializer(PlacementSerializer):
    average_rating = serializers.FloatField(read_only=True, allow_null=True)
    review_count = serializers.IntegerField(read_only=True)

    class Meta(PlacementSerializer.Meta):
        fields = [*PlacementSerializer.Meta.fields, "average_rating", "review_count"]


def catalog_rows(queryset, order):
    published = Q(applications__review__status=Review.Status.PUBLISHED)
    rows = queryset.select_related("organization", "reference").annotate(
        average_rating=Avg("applications__review__rating", filter=published),
        review_count=Count("applications__review", filter=published),
    )
    return sort_catalog(rows, order)


class PlacementList(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = CatalogPlacementSerializer

    def options(self):
        filters = CatalogFilters(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return filters.validated_data

    def get_queryset(self):
        options = self.options()
        filtered = apply_terms(apply_facets(base_catalog(options), options), options["search_terms"])
        return catalog_rows(filtered, options.get("sort", "catalog"))

    def list(self, request, *args, **kwargs):
        options = self.options()
        base = base_catalog(options)
        filtered = apply_terms(apply_facets(base, options), options["search_terms"])
        rows = catalog_rows(filtered, options.get("sort", "catalog"))

        # Unpaged clients (favorites, comparison, matching hints) retain the
        # exact array contract. Only page/page_size opts into the envelope.
        if "page" not in options and "page_size" not in options:
            return Response(self.get_serializer(rows, many=True).data)

        page_size = options.get("page_size", DEFAULT_PAGE_SIZE)
        count = filtered.count()
        pages = max(1, (count + page_size - 1) // page_size)
        page = min(options.get("page", 1), pages)
        offset = (page - 1) * page_size

        def page_url(number):
            url = replace_query_param(request.build_absolute_uri(), "page", number)
            return replace_query_param(url, "page_size", page_size)

        return Response({
            "count": count, "page": page, "page_size": page_size, "pages": pages,
            "next": page_url(page + 1) if page < pages else None,
            "previous": page_url(page - 1) if page > 1 else None,
            "facets": facet_values(base),
            "results": self.get_serializer(rows[offset:offset + page_size], many=True).data,
        })


class PlacementDetail(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = PlacementSerializer
    queryset = Placement.objects.public().select_related("organization", "reference")
