import sqlite3

import pytest
from conftest import SCRIPT

from masri.core import database, paths
from masri.projects import manager


def test_import_keeps_project_1_and_original_file(legacy):
    before = legacy.read_bytes()
    database.initialize()
    p = manager.get(1)
    assert (p.name, p.script, p.created_at) == ("test 1", SCRIPT, "2026-12-25 18:22:32")
    assert p.updated_at == p.created_at
    assert legacy.read_bytes() == before


def test_second_start_does_not_reimport(ready):
    manager.update(1, "جديد", "نص", "Ahmed", "Stickman")
    database.initialize()
    assert manager.get(1).name == "جديد"


def test_new_install_without_old_database(legacy):
    legacy.unlink()
    database.initialize()
    assert manager.list_all() == []


def test_new_ids_continue_after_project_1(ready):
    assert manager.create("a", "b", "Ahmed", "Whiteboard") == 2


def test_failed_migration_changes_nothing(ready, monkeypatch):
    bad = database.MIGRATIONS + [("ALTER TABLE projects ADD COLUMN x TEXT", "UPDATE projects SET script=''", "BROKEN")]
    monkeypatch.setattr(database, "MIGRATIONS", bad)
    monkeypatch.setattr(database, "LATEST_VERSION", len(bad))
    with pytest.raises(sqlite3.Error):
        database.migrate()
    with database.read() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == database.LATEST_VERSION - 1
        assert "x" not in [r[1] for r in c.execute("PRAGMA table_info(projects)")]
    assert manager.get(1).script == SCRIPT


def test_backup_is_made_before_migration(ready):
    copies = list(paths.backups_dir().glob("*before-v*.db"))
    assert len(copies) == 1
    c = sqlite3.connect(copies[0])
    assert c.execute("SELECT script FROM projects WHERE id=1").fetchone()[0] == SCRIPT
    c.close()


def test_newer_database_is_refused(ready):
    c = sqlite3.connect(paths.database_path())
    c.execute("PRAGMA user_version = 99")
    c.close()
    with pytest.raises(database.DatabaseError):
        database.initialize()


def test_damaged_original_is_not_imported(legacy):
    legacy.write_bytes(b"not a database" * 500)
    with pytest.raises(database.DatabaseError):
        database.initialize()
    assert not paths.database_path().exists()


def test_error_rolls_back_and_closes(ready):
    with pytest.raises(ValueError):
        with database.connect() as c:
            c.execute("DELETE FROM projects")
            raise ValueError
    assert manager.get(1)
    with pytest.raises(sqlite3.ProgrammingError):
        c.execute("SELECT 1")


def test_upgrade_from_phase_2_database(ready, monkeypatch):
    """A database already at version 2 gains voices and script history and keeps its data."""
    paths.database_path().unlink()
    full = database.MIGRATIONS
    monkeypatch.setattr(database, "MIGRATIONS", full[:2])
    monkeypatch.setattr(database, "LATEST_VERSION", 2)
    database.initialize()
    monkeypatch.setattr(database, "MIGRATIONS", full)
    monkeypatch.setattr(database, "LATEST_VERSION", 3)
    database.initialize()
    assert manager.get(1).script == SCRIPT and manager.earlier_scripts(1) == []
