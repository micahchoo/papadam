"""When a recording was made or its story took place, as well as people know it."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date
from typing import TYPE_CHECKING

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.models import Group
from papadapi.common.permissions import IsGroupOwnerMemberOrReadOnly, visible_items

from .models import MediaStore

if TYPE_CHECKING:
    from rest_framework.request import Request

_FORM = re.compile(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", re.ASCII)


def is_when(text: str) -> bool:
    """A year, a month or a day that exists and is not in the future."""
    found = _FORM.fullmatch(text)
    if not found:
        return False
    year, month, day = found.groups()
    try:
        return date(int(year), int(month or 1), int(day or 1)) <= timezone.localdate()
    except ValueError:
        return False


def in_year(year: str) -> Q:
    """Nobody said when it was: then the year in which it was added counts."""
    if not re.fullmatch(r"\d{4}", year, re.ASCII) or year == "0000":
        return Q(pk__in=[])
    return Q(happened__startswith=year) | Q(happened="", created_at__year=int(year))


class YearsView(APIView):
    """How many recordings of a collection belong to each year, the oldest first."""

    permission_classes = [IsGroupOwnerMemberOrReadOnly]

    def get(self, request: Request, id: int) -> Response:
        group = get_object_or_404(Group, id=id)
        seen = MediaStore.objects.filter(
            visible_items(request.user), group=group, is_delete=False
        )
        years = Counter(
            happened[:4] or f"{timezone.localtime(added).year:04}"
            for happened, added in seen.values_list("happened", "created_at")
        )
        return Response([{"year": y, "count": n} for y, n in sorted(years.items())])
