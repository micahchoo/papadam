"""The files that an import puts into the storage.

When a transaction fails, the database forgets the rows, but the storage keeps
the files. An exchange tries again each hour, and each try would leave a copy.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from papadapi.common.bin import erase_at_once

if TYPE_CHECKING:
    from papadapi.common.bin import HoldsFiles


class Stored:
    def __init__(self) -> None:
        self._owners: list[HoldsFiles] = []

    def save[M: HoldsFiles](self, owner: M, **options: Any) -> M:
        # Before it is saved: its second file can fail after its first is stored
        self._owners.append(owner)
        owner.save(**options)
        return owner

    def erase(self) -> None:
        """Call it after the transaction: what a row still uses stays."""
        for owner in self._owners:
            for field in owner.file_fields():
                file = getattr(owner, field)
                # Without _committed it has only the name that the sender gave
                if file and getattr(file, "_committed", False):
                    erase_at_once(file.name)
