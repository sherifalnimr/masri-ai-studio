"""Long work that keeps going when the page is closed or refreshed, and keeps the computer awake meanwhile."""
import logging
import subprocess
import sys
import threading
from dataclasses import dataclass
from typing import Any

log = logging.getLogger("masri.jobs")


@dataclass(frozen=True)
class State:
    kind: str = "idle"  # idle, busy, done, stopped or failed
    fraction: float = 0.0
    message: str = ""
    value: Any = None


class Job:
    """One piece of work at a time. `work` is a generator of (fraction, message) that may end with a value."""

    def __init__(self, name, stopped, explained):
        self.name = name
        self._stopped, self._explained = stopped, explained  # exception types
        self._changed = threading.Condition()
        self._state, self._version = State(), 0

    @property
    def state(self):
        return self._state

    @property
    def busy(self):
        return self._state.kind == "busy"

    def _set(self, state):
        with self._changed:
            self._state = state
            self._version += 1
            self._changed.notify_all()

    def start(self, work):
        """Returns False if this job is already running."""
        with self._changed:
            if self.busy:
                return False
            self._state = State("busy", 0.0, "بنبدأ")
            self._version += 1
            self._changed.notify_all()
        threading.Thread(target=self._run, args=(work,), name=f"masri-{self.name}", daemon=True).start()
        return True

    def _run(self, work):
        awake = None
        log.info("%s started", self.name)
        try:
            if sys.platform == "darwin":
                awake = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-m"])
            elif sys.platform == "win32":
                import ctypes  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED; Windows forgets it when this thread ends
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
            value = None
            for step in work:
                if isinstance(step, tuple):
                    self._set(State("busy", *step))
                else:
                    value = step
            log.info("%s finished", self.name)
            self._set(State("done", 1.0, "", value))
        except self._stopped:
            log.info("%s stopped by the user", self.name)
            self._set(State("stopped"))
        except self._explained as error:
            log.error("%s failed: %s", self.name, error)
            self._set(State("failed", message=str(error)))
        except Exception:
            log.exception("%s failed", self.name)
            self._set(State("failed", message="حصلت مشكلة. اللي اتعمل محفوظ، والتفاصيل في ملف masri.log."))
        finally:
            if awake is not None:
                awake.kill()
                awake.wait()

    def follow(self):
        """Yields the current state and every change until the work ends. Many pages can follow at once."""
        seen = -1
        while True:
            with self._changed:
                self._changed.wait_for(lambda: self._version != seen, timeout=30)
                state, seen = self._state, self._version
            yield state
            if state.kind != "busy":
                return
