from __future__ import annotations

import re
from html import unescape
from itertools import chain
from typing import TYPE_CHECKING, Any

from django.contrib.auth.models import AnonymousUser  # noqa: TC002
from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone
from django.utils.html import strip_tags
from rest_framework.exceptions import ValidationError

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.models import Tags, tag_name
from papadapi.common.permissions import visible_groups, visible_items

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from django.db.models import QuerySet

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


def find_tags(names: Iterable[str]) -> list[Tags]:
    """The tag of each name; a new name gets a new tag.

    Call this before you store the item: a name that is too long is refused here.
    """
    cleaned = map(tag_name, names)
    wanted = list(dict.fromkeys(name for name in cleaned if name))
    longest = Tags._meta.get_field("name").max_length or 0
    if any(len(name) > longest for name in wanted):
        raise ValidationError(
            {"tags": [f"A tag can have at most {longest} characters."]}
        )
    if not wanted:
        return []
    rows = Tags.objects.filter(name__in=wanted)
    known = {tag.name: tag for tag in rows}
    new = [name for name in wanted if name not in known]
    if new:
        # Somebody else can make the same tag at this moment: then theirs is used.
        # In one order for all, or two people could wait for each other.
        Tags.objects.bulk_create(
            [Tags(name=name) for name in sorted(new)], ignore_conflicts=True
        )
        known |= {tag.name: tag for tag in rows.filter(name__in=new)}
    return [known[name] for name in wanted]


def count_tags(tags: Iterable[Tags]) -> None:
    """Store how many recordings and notes have each tag, also those in the bin."""
    Tags.objects.filter(pk__in=[tag.pk for tag in tags]).update(
        # A tag that nothing has keeps 1, as a new tag does
        count=Greatest(_uses(MediaStore) + _uses(Annotation), 1),
        updated_at=timezone.now(),
    )


def _uses(model: type[MediaStore | Annotation]) -> Coalesce:
    """Counted for each kind alone: one join of both would multiply them."""
    links: QuerySet[Any] = model.tags.through._default_manager.all()
    of_tag = links.filter(tags=OuterRef("pk")).order_by().values("tags")
    return Coalesce(Subquery(of_tag.annotate(n=Count("pk")).values("n")), 0)


def add_tags(item: MediaStore | Annotation, tags: list[Tags]) -> None:
    if tags:  # most uploads have none, and an empty step still opens a transaction
        item.tags.add(*tags)
        count_tags(tags)


def tag_with(item: MediaStore | Annotation, names: Iterable[str]) -> None:
    """Add the tags with these names to an item that is already stored."""
    add_tags(item, find_tags(names))


def tag_many(wanted: Iterable[tuple[MediaStore | Annotation, list[str]]]) -> None:
    """Add to each stored item the tags with its names, in a few trips for all.

    In a long transaction, call this last: from here to its end, each other
    person who uses one of these tags waits.
    """
    wanted = list(wanted)
    tags = find_tags(name for _, names in wanted for name in names)
    if not tags:
        return
    known = {tag.name: tag.pk for tag in tags}
    for model, column in ((MediaStore, "mediastore_id"), (Annotation, "annotation_id")):
        links: QuerySet[Any] = model.tags.through._default_manager.all()
        links.bulk_create(
            [
                links.model(**{column: item.pk, "tags_id": known[name]})
                for item, names in wanted
                if isinstance(item, model)
                for name in map(tag_name, names)
                if name
            ],
            ignore_conflicts=True,  # one name can come twice
        )
    count_tags(tags)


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
