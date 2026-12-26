"""SQLite access, first-run import, backups and migrations."""
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import paths

log = logging.getLogger("masri.database")


class DatabaseError(RuntimeError):
    """A database problem that must stop the app instead of risking data."""


# Never edit a released migration. Append a new one.
MIGRATIONS = [
    # 1: the original table, unchanged
    ("""CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            script TEXT NOT NULL,
            voice_mode TEXT,
            video_style TEXT,
            language TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",),
    # 2: last-edited time
    (
        "ALTER TABLE projects ADD COLUMN updated_at TIMESTAMP",
        "UPDATE projects SET updated_at = created_at",
    ),
    # 3: the chosen voice, and earlier versions of every script
    (
        "ALTER TABLE projects ADD COLUMN voice_id TEXT",
        """CREATE TABLE script_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL REFERENCES projects(id),
            script TEXT NOT NULL,
            replaced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    ),
]
LATEST_VERSION = len(MIGRATIONS)


def _open(path: Path) -> sqlite3.Connection:
    # isolation_level=None: transactions are explicit, so schema changes roll back too.
    connection = sqlite3.connect(path, timeout=10, isolation_level=None)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def connect():
    """One transaction. Commits on success, rolls back on error, always closes."""
    connection = _open(paths.database_path())
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()


@contextmanager
def read():
    connection = _open(paths.database_path())
    try:
        yield connection
    finally:
        connection.close()


def _check(connection: sqlite3.Connection, label) -> None:
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as error:
        raise DatabaseError(f"{label} is damaged: {error}") from error
    if result != "ok":
        raise DatabaseError(f"{label} is damaged: {result}")


def _copy(source: Path, target: Path) -> None:
    """Verified copy. The target only appears once it is complete and correct."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    src = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    try:
        _check(src, source)
        dst = sqlite3.connect(partial)
        try:
            src.backup(dst)
            _check(dst, partial)
            if list(src.iterdump()) != list(dst.iterdump()):
                raise DatabaseError("The copy does not match the original.")
        finally:
            dst.close()
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    finally:
        src.close()
    os.replace(partial, target)


def backup(reason: str = "manual") -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = paths.backups_dir() / f"masriai-{stamp}-{reason}.db"
    _copy(paths.database_path(), target)
    log.info("Backup created: %s", target)
    return target


def migrate() -> int:
    connection = _open(paths.database_path())
    try:
        _check(connection, "The database")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > LATEST_VERSION:
            raise DatabaseError("This database was made by a newer version of the app.")
        has_data = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'projects'"
        ).fetchone()
        if version < LATEST_VERSION and has_data:
            backup(f"before-v{LATEST_VERSION}")
        for number in range(version + 1, LATEST_VERSION + 1):
            connection.execute("BEGIN IMMEDIATE")
            try:
                for statement in MIGRATIONS[number - 1]:
                    connection.execute(statement)
                connection.execute(f"PRAGMA user_version = {number}")
                connection.execute("COMMIT")
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            log.info("Database migrated to version %s", number)
        return LATEST_VERSION
    finally:
        connection.close()


def initialize() -> None:
    """Prepare the database. The original project database is copied, never changed."""
    target = paths.database_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() and paths.LEGACY_DATABASE.exists():
        _copy(paths.LEGACY_DATABASE, target)
        log.info("Imported existing projects from %s", paths.LEGACY_DATABASE)
    migrate()
