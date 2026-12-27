"""The bin: deleted things wait here before they are erased."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import structlog
from django.db import models, transaction
from django.dispatch import Signal
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from papadapi.common.models import Group

log = structlog.get_logger(__name__)

MIN_DAYS_BEFORE_ERASE = 7

# Sent with item= and delete_at=, inside the same transaction. What belongs to
# an item goes to the bin, and comes back, together with it.
binned = Signal()
restored = Signal()


def erase_time(group: Group) -> datetime:
    """Even a collection that waits 0 days gives time to change one's mind."""
    return timezone.now() + timedelta(
        days=max(group.delete_wait_for, MIN_DAYS_BEFORE_ERASE)
    )


class Binnable(models.Model):
    """For a model with ``is_delete`` and ``group``.

    Without ``delete_at`` an item with ``is_delete`` was removed by an
    administrator: nobody can take it back, and it is never erased.
    """

    delete_at = models.DateTimeField(
        _("Erase after"), blank=True, null=True, editable=False
    )

    class Meta:
        abstract = True

    # update() and not save(): saving a note or a recording has side effects
    def _mark(self, **changes: Any) -> None:
        type(self)._default_manager.filter(pk=self.pk).update(**changes)
        self.refresh_from_db()

    @transaction.atomic
    def put_in_bin(self) -> None:
        self._mark(is_delete=True, delete_at=erase_time(self.group))  # type: ignore[attr-defined]  # TYPE_DEBT: each subclass has a group
        binned.send(type(self), item=self, delete_at=self.delete_at)

    @transaction.atomic
    def take_from_bin(self) -> None:
        delete_at = self.delete_at
        self._mark(is_delete=False, delete_at=None)
        restored.send(type(self), item=self, delete_at=delete_at)


IN_BIN = {"is_delete": True, "delete_at__isnull": False}


def erase_due(now: datetime | None = None) -> int:
    """Erase everything whose waiting time is over."""
    count = 0
    for model in Binnable.__subclasses__():
        due = model._default_manager.filter(
            **IN_BIN, delete_at__lte=now or timezone.now()
        )
        erased = due.delete()[0]
        if erased:
            log.info("bin_erased", kind=model.__name__, rows=erased)
        count += erased
    return count
