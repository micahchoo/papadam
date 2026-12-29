"""The bin: deleted things wait here before they are erased."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, ClassVar, Self

import structlog
from django.core.files.storage import default_storage
from django.db import models, transaction
from django.db.models import Q
from django.dispatch import Signal
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from papadapi.common.files import hls_folder
from papadapi.common.photos import without_place

if TYPE_CHECKING:
    import uuid

    from django.db.models import QuerySet

    from papadapi.common.models import Group

log = structlog.get_logger(__name__)

MIN_DAYS_BEFORE_ERASE = 7

# Sent with item= and delete_at=, inside the same transaction. What belongs to
# an item goes to the bin, and comes back, together with it.
binned = Signal()
restored = Signal()

# The time of notes whose recording an administrator took away. They come back with
# it, and only they: other deleted notes have another time, or none. Never due.
WITH_ITS_RECORDING = datetime(3000, 1, 1, tzinfo=UTC)


def erase_time(group: Group) -> datetime:
    """Even a collection that waits 0 days gives time to change one's mind."""
    return timezone.now() + timedelta(
        days=max(group.delete_wait_for, MIN_DAYS_BEFORE_ERASE)
    )


class HoldsFiles(models.Model):
    """For a model with stored files: backup, proof and erasing know them."""

    class Meta:
        abstract = True

    # Fields with a file name that are not a FileField
    more_file_fields: ClassVar[tuple[str, ...]] = ()

    def save(self, *args: Any, **kwargs: Any) -> None:
        for field in self._meta.fields:
            new = isinstance(field, models.FileField) and getattr(self, field.name)
            if new and not new._committed:
                new.file = without_place(new.file)
        super().save(*args, **kwargs)

    @classmethod
    def file_fields(cls: type[Self]) -> list[str]:
        files = [f.name for f in cls._meta.fields if isinstance(f, models.FileField)]
        return [*files, *cls.more_file_fields]

    def named(self) -> set[str]:
        """The names in its fields; of an HLS stream, only the playlist."""
        names = {str(getattr(self, field) or "") for field in self.file_fields()}
        return names - {""}

    def stored(self) -> set[str]:
        """Its files; a name that ends in / is a folder with an HLS stream."""
        return {hls_folder(name) or name for name in self.named()}


def file_holders() -> list[type[HoldsFiles]]:
    """Every model with files, also one that does not go through the bin."""
    return _stored_models(HoldsFiles)  # type: ignore[type-abstract]  # TYPE_DEBT: abstract only for Django


def bin_models() -> list[type[Binnable]]:
    """Every model that waits in the bin before it is erased."""
    return _stored_models(Binnable)  # type: ignore[type-abstract]  # TYPE_DEBT: abstract only for Django


def _stored_models[M: models.Model](base: type[M]) -> list[type[M]]:
    """Every model below *base* that has a table, however deep it is."""
    found = [m for child in base.__subclasses__() for m in _stored_models(child)]
    return found if base._meta.abstract else [base, *found]


class Binnable(HoldsFiles):
    """For a model with ``is_delete`` and ``group``.

    Without ``delete_at`` an item with ``is_delete`` was removed by an
    administrator: nobody can take it back, and it is never erased.
    """

    delete_at = models.DateTimeField(
        _("Erase after"), blank=True, null=True, editable=False
    )
    # Its uuid in the archive where it was made; empty when that is here
    origin = models.UUIDField(blank=True, null=True, editable=False, db_index=True)

    class Meta:
        abstract = True

    @property
    def world_id(self) -> uuid.UUID:
        """The same in every archive that has a copy; see importexport/sync.py."""
        here: uuid.UUID = self.uuid  # type: ignore[attr-defined]  # TYPE_DEBT: each subclass has a uuid
        return self.origin or here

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


def _in_use(name: str) -> bool:
    """A copy of a recording or a note shares the files of the original.

    One question for all models: a person waits for the answer. It also sees
    them all at the same moment.
    """
    how = "startswith" if name.endswith("/") else "exact"
    first, *others = (
        model._default_manager.filter(
            Q(*((f"{field}__{how}", name) for field in fields), _connector=Q.OR)
        )
        for model in file_holders()
        if (fields := model.file_fields())  # an empty Q would match every row
    )
    return first.union(*others, all=True).exists()


def erase_files(names: set[str], now: datetime) -> None:
    """Delete the files that no recording and no note uses any more."""
    for name in sorted(names):
        if _in_use(name):
            continue
        try:
            if name.endswith("/"):
                files = [name + part for part in default_storage.listdir(name)[1]]
            else:
                files = [name]
            for file in files:
                # A file this new may belong to a row that is not saved yet
                if default_storage.get_modified_time(file) < now - timedelta(days=1):
                    default_storage.delete(file)
        except Exception as exc:  # noqa: BLE001 — one missing file must not keep the others
            log.warning("file_not_erased", name=name, error=str(exc))
        else:
            log.info("file_erased", name=name)


def erase_at_once(name: str | None) -> None:
    """Also a file of today: it can be the voice of a person."""
    if name:
        soon = timezone.now() + timedelta(days=2)
        transaction.on_commit(lambda: erase_files({name}, soon))


def erase(items: list[QuerySet[Any]], now: datetime) -> int:
    """Delete the rows for ever, then the files that nothing else uses.

    Rows first: when the work stops in the middle, a file is left over. The
    other order could leave a recording without its sound.
    """
    names = {name for found in items for item in found for name in item.stored()}
    with transaction.atomic():
        count = sum(found.delete()[0] for found in items)
        transaction.on_commit(lambda: erase_files(names, now))
    return count


def erase_due(now: datetime | None = None) -> int:
    """Erase everything whose waiting time is over."""
    now = now or timezone.now()
    due = Q(**IN_BIN, delete_at__lte=now)
    count = erase([m._default_manager.filter(due) for m in bin_models()], now)
    if count:
        log.info("bin_erased", rows=count)
    return count
