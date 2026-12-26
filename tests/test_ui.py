import sqlite3
import urllib.request

import pytest
from conftest import SCRIPT

from masri.projects import manager
from masri.ui import main_window as ui


def test_project_1_opens_with_its_original_text(ready):
    _, name, text, voice, style, project_id, _ = ui.open_project(1, "", "", "Ahmed", "Stickman", None)
    assert (name, text, voice, style, project_id) == ("test 1", SCRIPT, "Ahmed", "Whiteboard", 1)


def test_switching_projects_saves_the_page_first(ready):
    ui.open_project(1, "", "نص جديد من غير اسم هنا كمان", "Yasmin", "Stickman", None)
    saved = manager.get(2)
    assert (saved.name, saved.voice_id, saved.video_style) == ("نص جديد من غير اسم", "Yasmin", "Stickman")


def test_replaced_script_can_be_brought_back(ready):
    ui.save("test 1", "نص تاني", "Ahmed", "Whiteboard", 1)
    assert manager.get(1).script == "نص تاني"
    assert ui.restore(1, "نص تاني")[0] == SCRIPT


def test_empty_page_saves_nothing(ready):
    ui.new_project(None, None, "Ahmed", "Whiteboard", None)
    ui.new_project("test 1", "", "Ahmed", "Whiteboard", 1)
    assert [p.id for p in manager.list_all()] == [1] and manager.get(1).script == SCRIPT


def test_failed_save_keeps_the_page(ready, monkeypatch):
    def busy(*_):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(manager, "update", busy)
    result = ui.open_project(None, "a", "b", "Ahmed", "Whiteboard", 1)
    assert result[1:3] == ("a", "b") and "لم يتم الحفظ" in result[-1]


def test_page_starts(ready, monkeypatch, tmp_path):
    monkeypatch.setattr(ui.producer, "exports_dir", lambda: tmp_path / "out")
    _, url, _ = (demo := ui.build()).launch(prevent_thread_lock=True, quiet=True, server_name="127.0.0.1")
    try:
        assert urllib.request.urlopen(url).status == 200
    finally:
        demo.close()


def test_opening_the_page_with_nothing_running_changes_nothing(ready):
    for outputs in (list(ui.resume_video()), [o[:4] for o in ui.resume_easel()]):
        assert outputs and all(part == ui.gr.skip() for page in outputs for part in page)
