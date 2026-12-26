"""Where user data lives. Nothing is ever written inside the application."""
import os
import sys
from pathlib import Path

APP_NAME = "MasriAIStudio"
CODE_ROOT = Path(__file__).resolve().parents[2]
LEGACY_DATABASE = CODE_ROOT / "projects" / "masriai.db"


def data_dir() -> Path:
    override = os.environ.get("MASRI_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / APP_NAME
    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base) if base else Path.home() / ".local" / "share") / APP_NAME


def database_path() -> Path:
    return data_dir() / "masriai.db"


def backups_dir() -> Path:
    return data_dir() / "backups"


def logs_dir() -> Path:
    override = os.environ.get("MASRI_LOG_DIR")
    return Path(override) if override else data_dir() / "logs"
