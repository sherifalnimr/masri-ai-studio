"""Exit code 0 when every pinned package is installed at the right version."""
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def ready():
    for line in (Path(__file__).resolve().parents[1] / "requirements.txt").read_text().splitlines():
        if "==" not in line:
            continue
        name, wanted = line.strip().split("==")
        try:
            if version(name).split("+")[0] != wanted:
                return False
        except PackageNotFoundError:
            return False
    return True


if __name__ == "__main__":
    sys.exit(0 if ready() else 1)
