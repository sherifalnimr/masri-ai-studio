"""Starts Masri AI Studio: python app.py"""
import os
import sys
import webbrowser

# Local-first: must be set before gradio is imported.
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

from masri.core import database, paths
from masri.core.log import setup_logging


def only_copy():
    """Two copies would not fit in memory. Returns the lock, or None when the app is already open."""
    paths.data_dir().mkdir(parents=True, exist_ok=True)
    lock = open(paths.data_dir() / "app.lock", "a+", encoding="utf-8")
    try:
        if sys.platform == "win32":
            import msvcrt
            lock.seek(1 << 20)  # far past the address, so the other copy can still read it
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.seek(0)
        address = lock.read().strip()
        print("Masri AI Studio is already open.", address)
        if address:
            webbrowser.open(address)
        return None
    lock.truncate(0)
    return lock


def main():
    lock = only_copy()
    if lock is None:
        return
    setup_logging()
    database.initialize()
    from masri.ui.main_window import launch
    page = launch(inbrowser=True, prevent_thread_lock=True)
    lock.write(page.local_url)
    lock.flush()
    page.block_thread()  # until the window is closed


if __name__ == "__main__":
    main()
