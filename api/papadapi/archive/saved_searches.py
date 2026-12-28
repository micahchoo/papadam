"""Searches that a person keeps under a name."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast
from urllib.parse import parse_qsl, urlencode

from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SavedSearch

if TYPE_CHECKING:
    from rest_framework.request import Request

    from papadapi.users.models import User

# What the search page understands (ui/src/routes/search)
_PARTS = {"q", "in", "kind", "speaker", "language", "tag", "year", "favourite"}
# One Hindi letter takes nine signs in an address
_LONGEST = 4000


class SavedSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedSearch
        fields = ("id", "name", "query")

    def validate_query(self, query: str) -> str:
        parts = [(k, v) for k, v in parse_qsl(query.lstrip("?")) if k in _PARTS]
        if not parts:
            raise serializers.ValidationError("There is no search in this.")
        kept = urlencode(parts)
        if len(kept) > _LONGEST:
            raise serializers.ValidationError("This search is too long.")
        return kept


class SavedSearchesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        mine = SavedSearch.objects.filter(user=request.user.pk)
        return Response(SavedSearchSerializer(mine, many=True).data)

    def post(self, request: Request) -> Response:
        """The same name again: the new search takes its place."""
        form = SavedSearchSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        saved, _ = SavedSearch.objects.update_or_create(
            user=cast("User", request.user),
            name=form.validated_data["name"],
            defaults={"query": form.validated_data["query"]},
        )
        return Response(
            SavedSearchSerializer(saved).data, status=status.HTTP_201_CREATED
        )


class SavedSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request: Request, pk: int) -> Response:
        get_object_or_404(SavedSearch, pk=pk, user=request.user.pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
