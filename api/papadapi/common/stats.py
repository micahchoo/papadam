"""How much arrived on each day."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.db.models import Count
from django.db.models.functions import TruncDate
from rest_framework import serializers

if TYPE_CHECKING:
    from django.db.models import QuerySet


class DailyStatsSerializer(serializers.Serializer):
    created_date = serializers.DateField()
    total = serializers.IntegerField()


def daily_counts(items: QuerySet[Any], field: str = "created_at") -> Any:
    """One row for each day with something, oldest first. All days, no pages:
    a chart that loses its end tells a lie."""
    rows = (
        items.order_by()
        .annotate(created_date=TruncDate(field))
        .values("created_date")
        .annotate(total=Count("pk"))
        .order_by("created_date")
    )
    return DailyStatsSerializer(rows, many=True).data
