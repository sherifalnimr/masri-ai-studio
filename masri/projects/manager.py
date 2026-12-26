from dataclasses import dataclass

from masri.core import database

FIELDS = "id, name, script, voice_id, video_style, created_at, updated_at"


@dataclass(frozen=True)
class Project:
    id: int
    name: str
    script: str
    voice_id: str
    video_style: str
    created_at: str
    updated_at: str


def create(name, script, voice_id, video_style) -> int:
    with database.connect() as connection:
        return connection.execute(
            """INSERT INTO projects (name, script, voice_mode, voice_id, video_style, language, updated_at)
               VALUES (?, ?, 'صوت جاهز', ?, ?, 'مصري', CURRENT_TIMESTAMP)""",
            (name, script, voice_id, video_style),
        ).lastrowid


def get(project_id):
    with database.read() as connection:
        row = connection.execute(
            f"SELECT {FIELDS} FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
    return Project(*row) if row else None


def list_all():
    with database.read() as connection:
        rows = connection.execute(
            f"SELECT {FIELDS} FROM projects ORDER BY updated_at DESC, id DESC").fetchall()
    return [Project(*row) for row in rows]


def earlier_scripts(project_id):
    """Replaced versions of a script, newest first."""
    with database.read() as connection:
        return [row[0] for row in connection.execute(
            "SELECT script FROM script_versions WHERE project_id = ? ORDER BY id DESC", (project_id,))]


def update(project_id, name, script, voice_id, video_style) -> bool:
    """Saves the project. Unchanged projects keep their last-edited time."""
    with database.connect() as connection:
        values = (name, script, voice_id, video_style)
        connection.execute(
            """INSERT INTO script_versions (project_id, script)
               SELECT id, script FROM projects WHERE id = ? AND script != ?""",
            (project_id, script),
        )
        connection.execute(
            """UPDATE projects SET name = ?, script = ?, voice_id = ?, video_style = ?,
               updated_at = CURRENT_TIMESTAMP
               WHERE id = ? AND (name, script, COALESCE(voice_id, ''), COALESCE(video_style, '')) != (?, ?, ?, ?)""",
            (*values, project_id, *values),
        )
        return connection.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is not None
