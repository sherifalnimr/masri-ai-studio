"""Puts Microsoft's C++ runtime files beside Python, where every library finds them. Run by install.ps1."""
import shutil
import sys
from pathlib import Path

found = [f for p in ("msvcp140*.dll", "vcruntime140*.dll", "concrt140.dll") for f in (Path(sys.prefix) / "Scripts").glob(p)]
if len(found) < 3:
    sys.exit("The runtime files are missing.")
for file in found:
    target = Path(sys.base_prefix) / file.name
    if not target.exists() or target.read_bytes() != file.read_bytes():
        shutil.copyfile(file, target)
