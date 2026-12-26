"""Installs the AI picture maker in its own folder. Run as a separate process so it can be stopped and resumed.

It has its own environment because its libraries need older versions than the voice does.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = "prism-ml/bonsai-image-ternary-4B-mlx-2bit"
REVISION = "2c24c81b934a658ba5590cf39088ba929985b4a8"
TOTAL = 3_885_000_000
FILES = ["LICENSE", "NOTICE.md", "tokenizer/*", "text_encoder-mlx-4bit/*.json", "text_encoder-mlx-4bit/model.safetensors",
         "transformer-packed-mflux/*", "vae/*"]
# From the publisher's own manifest.
CHECKS = {
    "text_encoder-mlx-4bit/model.safetensors": "e240c0bdc0ebb0681bf0da0f98d9719fd6ebe269a3633f81542c13e81345651d",
    "transformer-packed-mflux/diffusion_pytorch_model.safetensors": "b21737bdf02690b7d662907781c4dc8b8bf22a2c98b823b1ca3336f48371a84f",
    "vae/diffusion_pytorch_model.safetensors": "ca70d2202afe6415bdbcb8793ba8cd99fd159cfe6192381504d6c4d3036e0f04",
}


def _size(folder):
    total = 0
    for path in folder.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_blocks * 512  # space really used, so half-finished files count correctly
        except (OSError, AttributeError):
            pass
    return total


def _same(path, wanted):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while block := file.read(8 << 20):
            digest.update(block)
    return digest.hexdigest() == wanted


def install(home, tell):
    home.mkdir(parents=True, exist_ok=True)
    python = home / "env" / "bin" / "python"
    if not (home / "env" / "ready").exists():
        tell("libraries", 0.01)
        shutil.rmtree(home / "env", ignore_errors=True)
        subprocess.run([sys.executable, "-m", "venv", str(home / "env")], check=True)
        pip = [str(python), "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check"]
        subprocess.run([*pip, "-r", str(ROOT / "requirements-pictures.txt")], check=True)
        # mflux without its extras: this app does not use them, and they add over 500 MB.
        subprocess.run([*pip, "--no-deps", "mflux==0.25.0"], check=True)
        subprocess.run([str(python), "-c", "import mlx.core, mflux.models.flux2.model.flux2_transformer.transformer"], check=True)
        (home / "env" / "ready").touch()

    model = home / "model"
    stop = threading.Event()

    def watch():
        while not stop.wait(2):
            tell("model", 0.05 + 0.9 * min(1, _size(model) / TOTAL))
    threading.Thread(target=watch, daemon=True).start()
    from huggingface_hub import snapshot_download
    snapshot_download(MODEL, revision=REVISION, local_dir=model, allow_patterns=FILES)
    stop.set()
    tell("checking", 0.96)
    for name, wanted in CHECKS.items():
        if not _same(model / name, wanted):
            (model / name).unlink()
            raise RuntimeError(f"{name} was damaged during the download")
    (home / "ready.json").write_text(json.dumps({"model": MODEL, "revision": REVISION}))


def main():
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)

    def tell(stage, fraction):
        answers.write(json.dumps({"stage": stage, "fraction": fraction}) + "\n")
        answers.flush()
    install(Path(sys.argv[1]), tell)
    tell("done", 1.0)


if __name__ == "__main__":
    main()
