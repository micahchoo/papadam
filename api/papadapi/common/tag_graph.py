"""Which tags a collection uses, and which of them meet on the same item."""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from django.db.models import QuerySet


def tag_graph(*kinds: QuerySet[Any]) -> dict[str, list[dict[str, Any]]]:
    """*kinds* are the recordings and the notes to count.

    ``value`` is a number of items: those with the tag, or with both tags.
    Each pair appears once, with the smaller id first.
    """
    names: dict[int, str] = {}
    used: Counter[int] = Counter()
    together: Counter[tuple[int, int]] = Counter()
    for items in kinds:
        tags_of: defaultdict[int, set[int]] = defaultdict(set)
        rows = items.filter(tags__isnull=False).values_list(
            "pk", "tags__id", "tags__name"
        )
        for item, tag, name in rows:
            names[tag] = name
            tags_of[item].add(tag)
        for tags in tags_of.values():
            used.update(tags)
            together.update(combinations(sorted(tags), 2))
    return {
        "nodes": [
            {"id": tag, "name": names[tag], "value": n}
            for tag, n in sorted(used.items(), key=lambda u: (-u[1], names[u[0]]))
        ],
        "links": [
            {"source": a, "target": b, "value": n}
            for (a, b), n in together.most_common()
        ],
    }
