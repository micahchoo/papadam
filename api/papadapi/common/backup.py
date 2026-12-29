"""A backup of the database and of every file, that proves itself.

    <folder>/files/<name in the storage>      each file once
    <folder>/2026-01-31/database.dump         one night
    <folder>/2026-01-31/files.json            its files: name -> [size, sha256]
    <folder>/last.json                        how the last try ended

Each night the new dump is restored into a second database, and the files are
counted from there: what counts is what comes back, not what was written. The
streams of recordings are left out, because they can be made again.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from tempfile import TemporaryFile
from typing import TYPE_CHECKING, Any

import structlog
from django.core.files.storage import default_storage
from django.db import connection, connections
from django.utils import timezone

from papadapi.common.bin import bin_models
from papadapi.common.models import Group
from papadapi.common.stored_files import file_names

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path

    from django.db.models import Model

log = structlog.get_logger(__name__)

KEEP_DAYS = 30
_CHECK = "backup_check"
_CHUNK = 1024 * 1024

# People work while a first backup runs for hours. A new try fetches only what is new
_TRIES = 3

Files = dict[str, list[Any]]


class BackupError(Exception):
    """The backup would not bring everything back."""


class FilesLostError(BackupError):
    """Everything is saved, apart from files that the storage does not have any more."""


# ── Database ──────────────────────────────────────────────────────────────────


def _postgres(*command: str, **kwargs: Any) -> None:
    db = connection.settings_dict
    env = {
        **os.environ,
        "PGHOST": str(db["HOST"]),
        "PGPORT": str(db["PORT"] or 5432),
        "PGUSER": str(db["USER"]),
        "PGPASSWORD": str(db["PASSWORD"]),
    }
    done = subprocess.run(command, env=env, stderr=subprocess.PIPE, **kwargs)  # noqa: S603 — fixed programs
    if done.returncode:
        said = done.stderr.decode(errors="replace")[-500:]
        raise BackupError(f"{command[0]}: {said}")


def dump(target: Path) -> None:
    with target.open("wb") as out:
        name = str(connection.settings_dict["NAME"])
        _postgres("pg_dump", "--format=custom", f"--dbname={name}", stdout=out)


def load(source: Path, database: str, instead_of: Iterable[str] = ()) -> None:
    """Load the dump in place of these tables: all of it, or nothing changes.

    The tables of today and not those of the dump: an older dump does not know the
    later ones. pg_restore cannot delete them in its own transaction, so it only writes
    the SQL. It writes all of it before psql starts, because psql would take the first
    half of a cut dump for the whole.
    """
    tables = ", ".join(map(connection.ops.quote_name, instead_of))
    drop = [f"--command=DROP TABLE {tables} CASCADE"] if tables else []
    with source.open("rb") as dumped, TemporaryFile() as sql:
        _postgres("pg_restore", "--no-owner", "--file=-", stdin=dumped, stdout=sql)
        sql.seek(0)
        whole = ("--no-psqlrc", "--set=ON_ERROR_STOP=1", "--single-transaction")
        command = ("psql", *whole, f"--dbname={database}", *drop, "--file=-")
        _postgres(*command, stdin=sql, stdout=subprocess.DEVNULL)


@contextmanager
def restored(source: Path) -> Iterator[str]:
    """Bring the dump back in a second database, and give its Django alias."""
    name = f"{connection.settings_dict['NAME']}_{_CHECK}"
    with connection.cursor() as cursor:
        cursor.execute(f'DROP DATABASE IF EXISTS "{name}"')
        cursor.execute(f'CREATE DATABASE "{name}"')
    connections.databases[_CHECK] = {**connection.settings_dict, "NAME": name}
    try:
        load(source, name)
        yield _CHECK
    finally:
        connections[_CHECK].close()
        del connections[_CHECK]
        del connections.databases[_CHECK]
        with connection.cursor() as cursor:
            cursor.execute(f'DROP DATABASE IF EXISTS "{name}"')


def _counts(using: str) -> dict[str, int]:
    models: list[type[Model]] = [Group, *bin_models()]
    return {m.__name__: m._default_manager.using(using).count() for m in models}


# ── Files ─────────────────────────────────────────────────────────────────────


def _path(folder: Path, name: str) -> Path:
    path = (folder / "files" / name).resolve()
    if not path.is_relative_to((folder / "files").resolve()):
        raise BackupError(f"unsafe name: {name}")
    return path


def _sum(path: Path) -> list[Any]:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK):
            digest.update(chunk)
    return [path.stat().st_size, digest.hexdigest()]


def _fetch(name: str, path: Path) -> list[Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    with default_storage.open(name) as source, part.open("wb") as target:
        shutil.copyfileobj(source, target, _CHUNK)
    if part.stat().st_size != default_storage.size(name):
        raise BackupError(f"cut short: {name}")
    part.replace(path)
    return _sum(path)


def _with_known_pieces(names: set[str], known: Files) -> set[str]:
    """Also the pieces of a voice note that only an earlier backup still has.

    The storage tells which pieces there are, so it cannot tell which it lost.
    """
    lists = {n.removesuffix(".m3u8") for n in names if n.endswith(".m3u8")}
    pieces = (n for n in known if n.endswith(".ts"))
    return names | {
        n for n in pieces if n.removesuffix(".ts").rstrip("0123456789") in lists
    }


def _copy_files(
    folder: Path, names: set[str], known: Files, today: date
) -> tuple[Files, list[str]]:
    """Fetch what is new. Read a thirtieth of the old ones again: disks decay.

    Return the files that the backup has, and the names of those that it cannot get.
    What it fetches also goes into *known*, so that a new try does not fetch it again.
    """
    files: Files = {}
    missing = []
    for name in sorted(names):
        path = _path(folder, name)
        turn = int(hashlib.sha256(name.encode()).hexdigest(), 16) % KEEP_DAYS
        good = name in known and path.exists()
        if good and turn == today.toordinal() % KEEP_DAYS:
            good = _sum(path) == known[name]
        if good:
            files[name] = known[name]
            continue
        try:
            files[name] = known[name] = _fetch(name, path)
        except Exception as exc:  # noqa: BLE001 — each storage has its own errors; collect them all
            log.error("backup_file_missing", name=name, error=str(exc))
            missing.append(name)
    return files, missing


def _are_lost(missing: list[str], saved: Files) -> bool:
    """The storage itself says that they are not there, and it is not empty.

    A storage that is away for a moment, or whose disk is not mounted, has lost
    nothing. A disk that is full leaves the file in the storage.
    """
    there = default_storage.exists
    try:
        return any(map(there, saved)) and not any(map(there, missing))
    except Exception as exc:  # noqa: BLE001 — whatever is wrong with it, it does not know
        log.warning("storage_away", error=str(exc))
        return False


# ── One night ─────────────────────────────────────────────────────────────────


def nights(folder: Path) -> list[Path]:
    """The finished backups, the oldest first."""
    found = folder.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]")
    return sorted(p for p in found if (p / "files.json").exists())


def _forget_old(folder: Path, today: date) -> None:
    """Delete nights that are too old, and the files that only they had."""
    kept = []
    for night in nights(folder):
        if date.fromisoformat(night.name) < today - timedelta(days=KEEP_DAYS):
            shutil.rmtree(night)
        else:
            kept.append(night)
    needed: set[str] = set()
    for night in kept:
        needed |= json.loads((night / "files.json").read_text()).keys()
    root = folder / "files"
    for path in [p for p in root.rglob("*") if p.is_file()]:
        if str(path.relative_to(root)) not in needed:
            path.unlink()


def _copy_all(
    folder: Path, work: Path, known: Files, today: date
) -> tuple[dict[str, int], Files, list[str]]:
    """The database first: a file that comes later is only not named by it."""
    before = _counts("default")
    dump(work / "database.dump")
    after = _counts("default")
    with restored(work / "database.dump") as copy:
        counts = _counts(copy)
        for kind, count in counts.items():
            # People may add or delete while the dump runs
            low, high = sorted((before[kind], after[kind]))
            if not low <= count <= high:
                raise BackupError(f"{kind}: {count} came back, not {before[kind]}")
        names = _with_known_pieces(file_names(copy), known)
        return counts, *_copy_files(folder, names, known, today)


def _back_up(folder: Path, today: date) -> dict[str, Any]:
    work = folder / "unfinished"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    earlier = nights(folder)
    known: Files = (
        json.loads((earlier[-1] / "files.json").read_text()) if earlier else {}
    )
    for tries_left in reversed(range(_TRIES)):
        counts, files, missing = _copy_all(folder, work, known, today)
        # A person replaced or erased the others after the dump. Without a new dump, the
        # backup would name a file that it does not have
        if not (tries_left and missing) or file_names().issuperset(missing):
            break
    (work / "files.json").write_text(json.dumps(files))
    night = folder / today.isoformat()
    shutil.rmtree(night, ignore_errors=True)
    work.rename(night)
    _forget_old(folder, today)
    size = sum(known[0] for known in files.values())
    return {
        "counts": counts,
        "files": len(files),
        "bytes": size,
        "missing": missing,
        "lost": bool(missing) and _are_lost(missing, files),
    }


def back_up(folder: Path, now: datetime | None = None) -> dict[str, Any]:
    """Make and prove the backup of today. ``last.json`` tells how it ended.

    When files are lost, the backup keeps all the others, and then it raises.
    """
    now = now or timezone.now()
    folder.mkdir(parents=True, exist_ok=True)
    last: dict[str, Any] = {"at": now.isoformat(), "ok": False}
    try:
        last |= _back_up(folder, now.date())
        if missing := last["missing"]:
            raise (FilesLostError if last["lost"] else BackupError)(
                f"Not complete. {len(missing)} files could not be saved: {missing[:5]}"
            )
        last["ok"] = True
        log.info("backup_done", **last)
    except Exception as exc:
        last["error"] = str(exc)
        log.error("backup_failed", error=str(exc))
        raise
    finally:
        (folder / "last.json").write_text(json.dumps(last))
    return last


# ── Bringing it back ──────────────────────────────────────────────────────────


def bring_back(folder: Path, night: Path) -> int:
    """Fill an empty site from a backup. It never touches a site with content."""
    if any(m._default_manager.exists() for m in bin_models()):
        raise BackupError("This site has recordings or notes. Use an empty one.")
    files: Files = json.loads((night / "files.json").read_text())
    # Look at all files before the first change
    for name, known in files.items():
        path = _path(folder, name)
        if not path.exists() or _sum(path) != known:
            raise BackupError(f"missing or damaged in the backup: {name}")
    # The database last: when a file does not arrive, the site is still empty and the
    # restore can run again
    for stored in files:
        if not default_storage.exists(stored):
            with _path(folder, stored).open("rb") as f:
                default_storage.save(stored, f)
    name = str(connection.settings_dict["NAME"])
    tables = connection.introspection.table_names()
    connection.close()
    load(night / "database.dump", name, tables)
    return len(files)
