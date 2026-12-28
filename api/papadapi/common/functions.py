from __future__ import annotations

import re
from html import unescape
from itertools import chain
from typing import TYPE_CHECKING, Any

from django.contrib.auth.models import AnonymousUser  # noqa: TC002
from django.db.models import Q
from django.utils.html import strip_tags

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.models import Tags
from papadapi.common.permissions import visible_groups, visible_items

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from papadapi.users.models import User


def plain(text: str | None) -> str:
    """The words of a text that may hold HTML from the old editor."""
    lines = re.sub(r"<br\s*/?>|</(?:p|li|div)>", "\n", text or "", flags=re.IGNORECASE)
    return unescape(strip_tags(lines)).strip()


def _parse_ids(raw: str) -> list[int]:
    """Read a comma-separated id list; ignore anything that is not a number."""
    return [int(part) for part in raw.split(",") if part.strip().isdecimal()]


def build_group_filter(
    user: User | AnonymousUser,
    search_from: str | None,
    search_collections: str | None,
    group_param: str | None = None,
) -> Q:
    """Build a Q filter for group-based access control.

    Shared by archive and annotation search views.  Every branch narrows
    ``visible_groups``, so no request parameter can widen what a user sees.
    The ``group_param`` argument supports the annotation view's
    ``?group=<id>`` shorthand.
    """
    groups = visible_groups(user)

    if search_from == "selected_collections" and search_collections is not None:
        groups = groups.filter(id__in=_parse_ids(search_collections))
    elif search_from == "my_collections" and not user.is_anonymous:
        groups = groups.filter(users=user)
    elif search_from == "public":
        groups = groups.filter(is_public=True, is_active=True)
    elif not search_from and group_param:
        groups = groups.filter(id__in=_parse_ids(group_param))

    return Q(group__in=groups) & visible_items(user)


def with_any(model: type[MediaStore | Annotation], **rule: str) -> Q:
    """Items of *model* with at least one tag, or one spoken line, that fits *rule*.

    A question inside the question, not a join: a join gives one row for each
    tag times each line, and the database must then sort them to find doubles.
    """
    return Q(pk__in=model.objects.filter(**rule).values("pk"))


def build_text_filter(
    model: type[MediaStore | Annotation],
    text: str,
    fields: dict[str, str],
    where: str | None,
) -> Q:
    """Find *text* in the field that *where* names, or in any of *fields*."""
    chosen = [fields[where]] if where in fields else fields.values()
    query = Q()
    for field in chosen:
        rule = {f"{field}__icontains": text}
        query |= with_any(model, **rule) if "__" in field else Q(**rule)
    return query


def is_truthy(val: Any) -> bool:
    """Parse a form-data boolean (string "True"/"true"/"1" or actual bool)."""
    if isinstance(val, bool):
        return val
    return str(val).lower() in ("true", "1", "yes")


def recalculate_tag_count(tag_instance: Tags) -> None:
    tag_count = (
        MediaStore.objects.filter(tags__id=tag_instance.id).count()
        + Annotation.objects.filter(tags__id=tag_instance.id).count()
    )
    # INFO: Explicitly handles the case where the tag is newly created and not
    # yet mapped to any media — set count to 1 to get started.
    if tag_count == 0:
        tag_instance.count = 1
    else:
        tag_instance.count = tag_count
    tag_instance.save()


def get_final_tags_count(
    media_tags_count: Iterable[Mapping[str, Any]],
    annotation_tags_count: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    data: dict[Any, dict[str, Any]] = {}
    for val in chain(media_tags_count, annotation_tags_count):
        key = val["tag_id"]
        if key in data:
            data[key]["count"] += val["count"]
        else:
            data[key] = dict(val)
    return list(data.values())


def create_or_update_tag(tag: str) -> Tags | None:
    tag_value = tag.lower().strip()
    if tag_value:
        t = Tags.objects.get_or_create(name=tag_value)[0]
        recalculate_tag_count(t)
        return t
    else:
        return None
