"""Makes one short video with the real voice model and checks it. Slow; not part of the normal tests."""
import os
import sys

sys.path.insert(0, os.getcwd())
from masri.core.log import setup_logging
from masri.video import producer
from masri.voice.engine import FAST

setup_logging()
for step in producer.produce("real test", "أهلا بيكم. النهارده هنتعلم حاجة جديدة.", "Mostafa", "Whiteboard", "720p", steps=FAST):
    if isinstance(step, tuple):
        print(f"{step[0]:.0%}", flush=True)
assert step.video.stat().st_size > 50_000 and step.seconds > 1.5
print("Finished:", step.video, f"{step.seconds:.1f}s")
