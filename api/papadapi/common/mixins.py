from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.http import Http404
from rest_framework.response import Response

from papadapi.common.body import fields_of
from papadapi.common.functions import count_tags, tag_with

if TYPE_CHECKING:
    from rest_framework.request import Request


class TagAddMixin:
    """Mixin for adding tags to a model instance.

    Expects the viewset to define queryset, serializer_class, etc.
    The model instance must have a ``.tags`` M2M field.
    """

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        m = self.get_object()  # type: ignore[attr-defined]  # TYPE_DEBT: mixin expects GenericViewSet
        tags: list[str] | str | None = fields_of(request).get("tags")
        if isinstance(tags, str):
            tags = tags.split(",")  # a form field; without this, one tag a letter
        if tags:
            tag_with(m, tags)
        serializer = self.get_serializer(m)  # type: ignore[attr-defined]
        return Response(serializer.data)


class TagRemoveMixin:
    """Mixin for removing tags from a model instance.

    Expects the viewset to define queryset, serializer_class, etc.
    The model instance must have a ``.tags`` M2M field.
    """

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        m = self.get_object()  # type: ignore[attr-defined]  # TYPE_DEBT: mixin expects GenericViewSet
        tags: list[int] | None = fields_of(request).get("tags")
        if tags:
            found = list(m.tags.filter(id__in=tags))
            if len(found) < len({str(tag_id) for tag_id in tags}):
                raise Http404
            m.tags.remove(*found)
            count_tags(found)
        serializer = self.get_serializer(m)  # type: ignore[attr-defined]
        return Response(serializer.data)
