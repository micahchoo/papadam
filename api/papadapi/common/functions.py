from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from django.contrib.auth.models import AnonymousUser  # noqa: TCH002
from django.db.models import Q

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.models import Group, Question, Tags
from papadapi.common.permissions import visible_groups, visible_items

if TYPE_CHECKING:
    from papadapi.users.models import User


def build_extra_group_response(raw_data: str | list | dict) -> list[dict[str, Any]]:
    """Parse extra_group_response JSON and expand Question details for each answer."""
    parsed = json.loads(raw_data) if isinstance(raw_data, str) else raw_data

    if not parsed:
        return []

    answers = parsed.get("answers", []) if isinstance(parsed, dict) else []
    if not answers:
        return []

    result: list[dict[str, Any]] = []
    for answer in answers:
        q = answer["question_id"]
        question = Question.objects.get(id=q)
        if question:
            result.append(
                {
                    "question_id": q,
                    "question": question.question,
                    "question_type": question.question_type,
                    "question_mandatory": question.question_mandatory,
                    "response": answer["response"],
                }
            )
    return result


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
    media_tags_count: list[dict[str, Any]],
    annotation_tags_count: list[dict[str, Any]],
    count: bool = False,
) -> list[dict[str, Any]]:
    data: dict[Any, dict[str, Any]] = {}
    for val in media_tags_count + annotation_tags_count:
        key = val["tag_id"] if count else val["id"]

        if key in data:
            if count:
                data[key]['count'] = data[key]['count'] + val['count']
            else:
                data[key]['value'] = data[key]['symbolSize'] + val['symbolSize']
                data[key]['symbolSize'] = (
                    data[key]['value'] if data[key]['value'] > 8 else 8
                )
                if data[key]['tag_in'] and val['tag_in']:
                    data[key]["category"] = 2
                elif data[key]['tag_in'] and not val['tag_in']:
                    data[key]["category"] = 0
                else:
                    data[key]["category"] = 1
        else:
            data[key] = val
            if not count:
                data[key]['value'] = data[key]['symbolSize']
                data[key]['symbolSize'] = (
                    data[key]['value'] if data[key]['value'] > 8 else 8
                )
    return list(data.values())


def get_related_tags(
    group: int | str,
    tag: int,
    links: list[dict[str, int]],
    media: bool = True,
    annotation: bool = True,
) -> list[dict[str, int]]:
    tag_obj = Tags.objects.filter(id=tag).first()
    group_obj = Group.objects.filter(id=group).first()
    if media and tag_obj and group_obj:
        related_tags = MediaStore.objects.filter(
            group=group_obj, tags=tag_obj
        ).distinct()
        return [
            {"source": tag, "target": rts_tag.id}
            for rts in related_tags
            for rts_tag in rts.tags.all()
            if tag != rts_tag.id
        ]
    return []


def create_or_update_tag(tag: str) -> Tags | None:
    tag_value = tag.lower().strip()
    if tag_value:
        t = Tags.objects.get_or_create(name=tag_value)[0]
        recalculate_tag_count(t)
        return t
    else:
        return None
