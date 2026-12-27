from django.db.models import Count, Q, QuerySet
from django.db.models.functions import TruncDate
from rest_framework import generics, mixins, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from papadapi.common.serializers import DailyStatsSerializer as UserStatsSerializer

from .models import User
from .permissions import IsSuperUser
from .serializers import UserSerializer


class SearchUserView(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self, *args: object, **kwargs: object) -> QuerySet[User]:
        """Find people by part of a name, or by their complete email address.

        No list of everyone, and no match on part of an address: both would
        let any member collect the accounts of the whole site.
        """
        text = self.request.GET.get("search", "").strip()
        if not text:
            return User.objects.none()
        return User.objects.filter(
            Q(username__icontains=text)
            | Q(email__iexact=text)
            | Q(first_name__icontains=text)
            | Q(last_name__icontains=text),
            is_active=True,
        ).order_by("username")


class InstanceUserStats(viewsets.GenericViewSet, generics.ListAPIView):

    queryset = User.objects.all()
    serializer_class = UserStatsSerializer
    permission_classes = [IsSuperUser]

    def get_paginated_response(self, data: list[dict[str, object]]) -> Response:
        return Response(data)

    def get_queryset(self) -> QuerySet[User]:
        data = (
            User.objects.values("id")
            .annotate(created_date=TruncDate("date_joined"))
            .order_by("created_date")
            .values("created_date")
            .annotate(**{"total": Count("created_date")})
        )
        return data  # type: ignore[return-value]
