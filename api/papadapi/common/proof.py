"""Prove that the stored files are still what people sent.

Each file gets a fingerprint in its first night. After that each night reads a
thirtieth of the files again, and every file that was not good the last time.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

import structlog
from django.core.files.storage import default_storage
from django.utils import timezone

from papadapi.common.models import FileProof
from papadapi.common.stored_files import file_names

log = structlog.get_logger(__name__)

DAYS = 30
_CHUNK = 1024 * 1024


def _fingerprint(name: str) -> tuple[int, str] | None:
    """None: the file is gone. Any other trouble with the storage raises."""
    if not default_storage.exists(name):
        return None
    digest, size = hashlib.sha256(), 0
    with default_storage.open(name) as stored:
        while chunk := stored.read(_CHUNK):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def _is_due(proof: FileProof, now: datetime) -> bool:
    turn = int(hashlib.sha256(proof.name.encode()).hexdigest(), 16) % DAYS
    return (
        proof.state != FileProof.State.GOOD
        or turn == now.toordinal() % DAYS
        # Its night can be lost when the computer was off
        or proof.checked_at < now - timedelta(days=DAYS)
    )


def prove_files(now: datetime | None = None) -> int:
    """Return how many files are not what they were."""
    now = now or timezone.now()
    names = file_names()
    known = {proof.name: proof for proof in FileProof.objects.all()}
    FileProof.objects.filter(name__in=known.keys() - names).delete()
    state = FileProof.State
    for name in sorted(names):
        proof = known.get(name)
        if proof and not _is_due(proof, now):
            continue
        found = _fingerprint(name)
        if proof is None:
            size, sha256 = found or (0, "")
            FileProof.objects.create(
                name=name,
                size=size,
                sha256=sha256,
                since=now,
                checked_at=now,
                state=state.GOOD if found else state.MISSING,
            )
            continue
        if found and not proof.sha256:  # it was away on its first night
            proof.size, proof.sha256 = found
            proof.since = now
        if found is None:
            proof.state = state.MISSING
        elif found == (proof.size, proof.sha256):
            proof.state = state.GOOD
        else:
            proof.state = state.CHANGED
        proof.checked_at = now
        proof.save()
    bad = FileProof.objects.exclude(state=state.GOOD)
    if missed := set(bad.values_list("name", flat=True)):
        # This can take hours, and meanwhile a voice was converted or a thing erased
        FileProof.objects.filter(name__in=missed - file_names()).delete()
    for proof in bad:
        log.error("file_not_as_it_was", name=proof.name, state=proof.state)
    return bad.count()
