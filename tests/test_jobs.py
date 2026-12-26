import threading

from masri.core.jobs import Job


class Stop(Exception):
    pass


def test_work_continues_when_the_page_goes_away():
    go = threading.Event()

    def work():
        yield 0.1, "a"
        go.wait(5)
        yield 0.9, "b"
        yield "result"
    job = Job("Test", Stop, KeyError)
    assert job.start(work()) and not job.start(work())
    page = job.follow()
    next(page)
    page.close()  # the browser tab is closed
    go.set()
    *_, last = job.follow()  # and opened again
    assert (last.kind, last.value) == ("done", "result")
    assert [s.kind for s in job.follow()] == ["done"]


def test_failures_are_explained_and_logged(caplog):
    def work(error):
        yield 0.1, "a"
        raise error
    job = Job("Test", Stop, KeyError)
    for error, kind in ((Stop(), "stopped"), (KeyError("no picture"), "failed"), (OSError("disk"), "failed")):
        job.start(work(error))
        assert [*job.follow()][-1].kind == kind
    assert "no picture" in caplog.text and "disk" in caplog.text
