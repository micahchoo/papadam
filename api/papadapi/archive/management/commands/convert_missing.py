"""Queue the conversion of every recording that has no stream yet."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.core.management.base import BaseCommand

from papadapi.archive.conversion import start_conversion, without_stream
from papadapi.archive.models import MediaStore
from papadapi.queue import enqueue_after

if TYPE_CHECKING:
    from argparse import ArgumentParser


class Command(BaseCommand):
    help = "Run once after the update that made the player use converted streams."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--all", action="store_true", help="make all of them again")

    def handle(self, *args: Any, **options: Any) -> None:
        # After a restore the names of the streams are there, but not the streams
        if options["all"]:
            MediaStore.objects.update(stream_name="")
        queued = sum(start_conversion(media) is not None for media in without_stream())
        self.stdout.write(f"{queued} recordings queued")
        # The conversion draws the sound as well; these were converted before that
        flat = MediaStore.objects.filter(sound_shape=[], is_delete=False)
        for media in flat.exclude(stream_name=""):
            enqueue_after("draw_sound", media.pk, delay=1)
