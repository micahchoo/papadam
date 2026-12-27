"""Queue the conversion of every recording that has no stream yet."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from papadapi.archive.conversion import start_conversion, without_stream


class Command(BaseCommand):
    help = "Run once after the update that made the player use converted streams."

    def handle(self, *args: Any, **options: Any) -> None:
        queued = sum(start_conversion(media) is not None for media in without_stream())
        self.stdout.write(f"{queued} recordings queued")
