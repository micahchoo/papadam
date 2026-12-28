"""Take the place out of the photos and videos that were stored before we did that."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db.models import FileField

from papadapi.common.bin import erase_at_once, file_holders
from papadapi.common.photos import without_place

if TYPE_CHECKING:
    from argparse import ArgumentParser

_KINDS = (
    ".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".avif",
    ".mp4", ".m4v", ".mov", ".3gp", ".m4a",
)  # fmt: skip


class Command(BaseCommand):
    help = "Run once after an update from before 2027. It reads every photo and video."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--look", action="store_true", help="count, change nothing")

    def handle(self, *args: Any, **options: Any) -> None:
        # A copy of a recording shares its file: old name -> new name
        done: dict[str, str] = {}
        for model in file_holders():
            for field in model._meta.fields:
                if not isinstance(field, FileField):
                    continue
                rows = model._default_manager
                for name in set(rows.values_list(field.name, flat=True)):
                    if not name or not name.lower().endswith(_KINDS):
                        continue
                    if name not in done:
                        done[name] = self._clean(name, look=options["look"])
                    if done[name] != name and not options["look"]:
                        rows.filter(**{field.name: name}).update(
                            **{field.name: done[name]}
                        )
        changed = [old for old, new in done.items() if old != new]
        for old in [] if options["look"] else changed:
            erase_at_once(old)
        files = "file" if len(changed) == 1 else "files"
        verb = "hold a place" if options["look"] else "cleaned"
        self.stdout.write(f"{len(changed)} {files} {verb}")

    def _clean(self, name: str, *, look: bool) -> str:
        """The name of the file without a place; the same name when it has none."""
        try:
            with default_storage.open(name) as stored:
                file = File(stored, name)
                clean = without_place(file)
                if clean is file:
                    return name
                return "" if look else default_storage.save(name, clean)
        except OSError as exc:
            self.stderr.write(f"{name}: {exc}")
            return name
