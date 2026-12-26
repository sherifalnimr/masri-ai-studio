import logging
from logging.handlers import RotatingFileHandler

from . import paths


def setup_logging() -> None:
    root = logging.getLogger("masri")
    if root.handlers:
        return
    paths.logs_dir().mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        paths.logs_dir() / "masri.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.INFO)
