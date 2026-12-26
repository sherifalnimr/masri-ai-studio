"""Windows: fails unless Microsoft's C++ runtime is loaded from the app's own Python folder."""
import ctypes
import sys
from pathlib import Path

import torch  # noqa: F401  needs the runtime

for name in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetModuleHandleW.restype = ctypes.c_void_p
    handle = kernel.GetModuleHandleW(name)
    path = ctypes.create_unicode_buffer(1000)
    kernel.GetModuleFileNameW(ctypes.c_void_p(handle), path, 1000)
    print(name, path.value)
    assert Path(path.value).parent.samefile(sys.base_prefix), name
