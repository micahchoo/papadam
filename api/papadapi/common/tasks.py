"""Background jobs for collections. The worker runs them; see papadapi/worker.py."""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog
from asgiref.sync import sync_to_async
from django.utils import timezone

from papadapi.common.bin import erase_due
from papadapi.common.models import Group

if TYPE_CHECKING:
    from datetime import datetime

log = structlog.get_logger(__name__)


def erase_closed_collections(now: datetime | None = None) -> int:
    """Erase each collection whose waiting time is over, with all it holds."""
    due = Group.objects.filter(is_active=False, delete_at__lte=now or timezone.now())
    count = 0
    for group in due:
        log.info("collection_erased", group_id=group.pk)
        group.delete()
        count += 1
    return count


async def erase_daily(ctx: dict) -> int:
    """A daily look instead of one job for each: it survives a lost Redis."""
    erased = await sync_to_async(erase_closed_collections)()
    return erased + await sync_to_async(erase_due)()
