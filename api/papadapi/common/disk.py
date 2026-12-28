"""How much room is left. People must hear it before the uploads fail."""

from __future__ import annotations

import shutil

LEAST_FREE = 0.2


def free_share() -> float:
    disk = shutil.disk_usage("/")
    return disk.free / disk.total
