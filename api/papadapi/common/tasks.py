"""Background jobs for collections. The worker runs them; see papadapi/worker.py."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import structlog
from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.management import call_command
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from papadapi.common.activity import forget_old_activity
from papadapi.common.backup import back_up
from papadapi.common.bin import bin_models, erase, erase_due
from papadapi.common.models import Group
from papadapi.common.proof import prove_files
from papadapi.common.uploads import forget_old_uploads

if TYPE_CHECKING:
    from datetime import datetime

log = structlog.get_logger(__name__)


def erase_closed_collections(now: datetime | None = None) -> int:
    """Erase each collection whose waiting time is over, with all it holds."""
    now = now or timezone.now()
    due = Group.objects.filter(is_active=False, delete_at__lte=now)
    count = 0
    for group in due:
        log.info("collection_erased", group_id=group.pk)
        with transaction.atomic():
            erase(
                [
                    model._default_manager.filter(Q(group=group))
                    for model in bin_models()
                ],
                now,
            )
            group.delete()
        count += 1
    return count


async def back_up_nightly(ctx: dict) -> None:
    """Before the erasing, so that a mistake of yesterday is still in it."""
    if settings.BACKUP_DIR:
        await sync_to_async(back_up)(Path(settings.BACKUP_DIR))


async def prove_nightly(ctx: dict) -> int:
    """After the erasing, so that what was erased is not looked for."""
    return await sync_to_async(prove_files)()


async def erase_daily(ctx: dict) -> int:
    """A daily look instead of one job for each: it survives a lost Redis."""
    erased = await sync_to_async(erase_closed_collections)()
    erased += await sync_to_async(forget_old_uploads)()
    erased += await sync_to_async(forget_old_activity)()
    erased += await sync_to_async(erase_due)()
    # Last, so that a failure here keeps nothing else from being erased
    await sync_to_async(lambda: call_command("flushexpiredtokens"))()
    return erased
