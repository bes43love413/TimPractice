from django.db.models import Avg, Count, Q
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny
from .models import Placement, Review
from .serializers import PlacementSerializer


class CatalogFilters(serializers.Serializer):
    work_format = serializers.ChoiceField(choices=Placement.Format.choices, required=False)
    course = serializers.IntegerField(min_value=1, max_value=6, required=False)
    payment = serializers.ChoiceField(choices=("paid", "unpaid", "unknown"), required=False)


class CatalogPlacementSerializer(PlacementSerializer):
    average_rating = serializers.FloatField(read_only=True, allow_null=True)
    review_count = serializers.IntegerField(read_only=True)

    class Meta(PlacementSerializer.Meta):
        fields = [*PlacementSerializer.Meta.fields, "average_rating", "review_count"]


class PlacementList(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = CatalogPlacementSerializer

    def get_queryset(self):
        filters = CatalogFilters(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        options = filters.validated_data
        places = Placement.objects.public().select_related("organization", "reference")
        if "work_format" in options:
            places = places.filter(work_format=options["work_format"])
        if "course" in options:
            places = places.filter(min_course__lte=options["course"])
        if "payment" in options:
            pay_filters = {"paid": {"stipend_rub__gt": 0}, "unpaid": {"stipend_rub": 0},
                           "unknown": {"stipend_rub__isnull": True}}
            places = places.filter(**pay_filters[options["payment"]])
        published = Q(applications__review__status=Review.Status.PUBLISHED)
        return places.annotate(
            average_rating=Avg("applications__review__rating", filter=published),
            review_count=Count("applications__review", filter=published),
        ).order_by("id")


class PlacementDetail(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = PlacementSerializer
    queryset = Placement.objects.public().select_related("organization", "reference")
