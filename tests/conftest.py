import sqlite3

import pytest

from masri.core import paths

SCRIPT = "النهارده هنتعلم حاجة جديدة.\nجاهزين؟ «ورقة، وقلم، وتركيز»"


@pytest.fixture
def legacy(tmp_path, monkeypatch):
    """An original-format database holding project 1, plus an empty data folder."""
    source = tmp_path / "old code" / "masriai.db"
    source.parent.mkdir()
    db = sqlite3.connect(source)
    db.execute("""CREATE TABLE projects (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
        script TEXT NOT NULL, voice_mode TEXT, video_style TEXT, language TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("INSERT INTO projects VALUES (1,'test 1',?,'صوت جاهز','Whiteboard','مصري','2026-12-25 18:22:32')", (SCRIPT,))
    db.commit()
    db.close()
    monkeypatch.setattr(paths, "LEGACY_DATABASE", source)
    monkeypatch.setenv("MASRI_DATA_DIR", str(tmp_path / "data"))
    return source


@pytest.fixture
def ready(legacy):
    from masri.core import database
    database.initialize()
    return legacy
