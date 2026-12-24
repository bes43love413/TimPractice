from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny
from .models import Placement
from .serializers import PlacementSerializer


class CatalogFilters(serializers.Serializer):
    work_format = serializers.ChoiceField(choices=Placement.Format.choices, required=False)


class PlacementList(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = PlacementSerializer

    def get_queryset(self):
        filters = CatalogFilters(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return Placement.objects.select_related("organization", "reference").filter(**filters.validated_data)


class PlacementDetail(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = PlacementSerializer
    queryset = Placement.objects.select_related("organization", "reference")
