from __future__ import annotations

from typing import TYPE_CHECKING

from django.db.models import Q, QuerySet
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from papadapi.common.stats import daily_counts

from .models import User
from .permissions import IsSuperUser
from .serializers import UserSerializer

if TYPE_CHECKING:
    from rest_framework.request import Request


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


class InstanceUserStats(viewsets.GenericViewSet):
    permission_classes = [IsSuperUser]

    def list(self, request: Request) -> Response:
        return Response(daily_counts(User.objects.all(), "date_joined"))
