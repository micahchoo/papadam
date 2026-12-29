"""A restore with the real programs of Postgres; the stubs are in test_backup.py."""

import secrets
import shutil

import pytest
from django.db import connection

from papadapi.common import backup
from papadapi.common.models import Group
from papadapi.conftest import GroupFactory

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        connection.vendor != "postgresql" or not shutil.which("psql"),
        reason="needs TEST_DATABASE_URL and the programs of Postgres",
    ),
]


@pytest.fixture
def night(tmp_path):
    """A backup of a site with one collection. Most of the dump is its long text."""
    GroupFactory(name="Before", description=secrets.token_hex(1_000_000))
    night = tmp_path / "2026-01-31"
    night.mkdir()
    backup.dump(night / "database.dump")
    (night / "files.json").write_text("{}")
    Group.objects.all().delete()
    return night


@pytest.fixture
def later_table():
    """What a newer version has: a table that the backup does not know."""
    with connection.cursor() as cursor:
        cursor.execute(
            "CREATE TABLE later (id serial, maker uuid REFERENCES users_user)"
        )
    yield
    with connection.cursor() as cursor:
        cursor.execute("DROP TABLE IF EXISTS later")


def rules():
    """Every table, constraint, index, and the owner and rights of the schema."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT conrelid::regclass::text, conname FROM pg_constraint"
            " WHERE connamespace = 'public'::regnamespace"
            " UNION ALL SELECT tablename, indexname FROM pg_indexes"
            " WHERE schemaname = 'public'"
            " UNION ALL SELECT nspowner::text, nspacl::text FROM pg_namespace"
            " WHERE nspname = 'public'"
        )
        return set(cursor.fetchall())


def test_a_backup_of_an_older_version_comes_back(night, later_table):
    expected = {r for r in rules() if r[0] != "later"}
    backup.bring_back(night.parent, night)
    assert [g.name for g in Group.objects.all()] == ["Before"]
    assert "later" not in connection.introspection.table_names()
    assert rules() == expected


@pytest.mark.parametrize("part", [0, 0.01, 0.5])
def test_a_cut_backup_changes_nothing(night, later_table, part):
    GroupFactory(name="Now")
    expected = rules()
    dump = night / "database.dump"
    whole = dump.read_bytes()
    dump.write_bytes(whole[: int(len(whole) * part)])
    with pytest.raises(backup.BackupError, match="pg_restore"):
        backup.bring_back(night.parent, night)
    assert [g.name for g in Group.objects.all()] == ["Now"]
    assert rules() == expected


def test_a_restore_that_stops_in_the_middle_changes_nothing(night, later_table):
    GroupFactory(name="Now")
    with connection.cursor() as cursor:  # its name is in the way of a table of the dump
        cursor.execute("CREATE VIEW in_the_way AS SELECT 1 AS id")
        cursor.execute("ALTER TABLE users_user RENAME TO kept")
        cursor.execute("ALTER VIEW in_the_way RENAME TO users_user")
    try:
        expected = rules()
        with pytest.raises(backup.BackupError, match="already exists"):
            backup.bring_back(night.parent, night)
        assert [g.name for g in Group.objects.all()] == ["Now"]
        assert rules() == expected
    finally:
        with connection.cursor() as cursor:
            cursor.execute("DROP VIEW users_user")
            cursor.execute("ALTER TABLE kept RENAME TO users_user")
