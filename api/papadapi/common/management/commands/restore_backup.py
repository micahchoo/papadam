"""Fill an empty site from a backup."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from papadapi.common.backup import BackupError, bring_back, nights

if TYPE_CHECKING:
    from argparse import ArgumentParser


class Command(BaseCommand):
    help = "Restore the newest backup, or the one of --date, into an empty site."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("folder", nargs="?", default=settings.BACKUP_DIR)
        parser.add_argument("--date", help="for example 2026-01-31")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["folder"]:
            raise CommandError("Name a folder, or set BACKUP_DIR.")
        folder = Path(options["folder"])
        wanted = options["date"]
        found = [n for n in nights(folder) if wanted in (None, n.name)]
        if not found:
            raise CommandError(f"No backup of {wanted or 'any day'} in {folder}")
        try:
            count = bring_back(folder, found[-1])
        except BackupError as exc:
            raise CommandError(str(exc)) from exc
        # The backup may come from an older version
        call_command("migrate", interactive=False)
        self.stdout.write(f"Restored {found[-1].name}: {count} files.")
        call_command("convert_missing", all=True)
