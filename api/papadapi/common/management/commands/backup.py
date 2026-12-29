"""Make a backup now and prove that it can be restored."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from papadapi.common.backup import BackupError, FilesLostError, back_up

if TYPE_CHECKING:
    from argparse import ArgumentParser


# scripts/update.sh goes on after this ending: such a file does not come back by itself,
# and the site would never get a new version again
LOST_FILES = 3


class Command(BaseCommand):
    help = "Save the database and all files, and check that they come back."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("folder", nargs="?", default=settings.BACKUP_DIR)

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["folder"]:
            raise CommandError("Name a folder, or set BACKUP_DIR.")
        try:
            last = back_up(Path(options["folder"]))
        except BackupError as exc:
            code = LOST_FILES if isinstance(exc, FilesLostError) else 1
            raise CommandError(str(exc), returncode=code) from exc
        self.stdout.write(f"Proven: {last['counts']}, {last['files']} files")
