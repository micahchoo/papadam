"""Write every collection into a folder that opens without the app."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from django.core.management.base import BaseCommand, CommandError

from papadapi.common.models import Group
from papadapi.importexport.folders import write_folders

if TYPE_CHECKING:
    from argparse import ArgumentParser


class Command(BaseCommand):
    help = "Write all collections, private ones too, as plain folders and tables."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("folder")

    def handle(self, *args: Any, **options: Any) -> None:
        folder = Path(options["folder"])
        if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
            raise CommandError("Name a new or an empty folder.")

        def put(name: str, path: str) -> None:
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)

        write_folders(Group.objects.order_by("id"), put, person=None)
        self.stdout.write(f"Written to {folder}. Start with READ ME.txt.")
