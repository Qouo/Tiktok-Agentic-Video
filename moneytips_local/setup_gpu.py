"""Set up local speech, speech recognition and a measured GPU smoke test on Windows."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
import venv

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / ".models"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
ASSETS = {
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


def hash_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def download_assets():
    MODELS.mkdir(exist_ok=True)
    for name, checksum in ASSETS.items():
        final = MODELS / name
        if final.exists() and hash_file(final) == checksum:
            continue
        print("Downloading", name, flush=True)
        with tempfile.TemporaryDirectory(dir=MODELS) as tmp:
            staged = Path(tmp) / name
            url = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/" + name
            with urllib.request.urlopen(url, timeout=120) as src, staged.open("wb") as out:
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    out.write(block)
            if hash_file(staged) != checksum:
                raise RuntimeError("Model checksum mismatch for " + name)
            staged.replace(final)


def setup():
    if os.name != "nt" or sys.version_info[:2] != (3, 10):
        raise SystemExit("Use the Windows launcher with Python 3.10.")
    if not PYTHON.exists():
        venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
    pip = [str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check"]
    installed = subprocess.run([str(PYTHON), "-c",
                                "from importlib.metadata import version; "
                                "assert version('kokoro-onnx') == '0.6.1'; "
                                "assert version('faster-whisper') == '1.2.1'"],
                               capture_output=True)
    if installed.returncode:
        subprocess.run(pip + ["kokoro-onnx==0.6.1", "faster-whisper==1.2.1"], check=True)
    # The two ONNX distributions share a module namespace. Isolate the GPU wheel.
    if not (ROOT / ".directml/onnxruntime_directml-1.21.0.dist-info/METADATA").exists():
        subprocess.run(pip + ["--no-deps", "--upgrade", "--target", str(ROOT / ".directml"),
                              "onnxruntime-directml==1.21.0"], check=True)
    download_assets()
    snapshot = ("from huggingface_hub import snapshot_download; "
                "snapshot_download('Systran/faster-whisper-base.en', "
                "revision='3d3d5dee26484f91867d81cb899cfcf72b96be6c', local_files_only={local})")
    cached = subprocess.run([str(PYTHON), "-c", snapshot.format(local=True)], capture_output=True)
    if cached.returncode:
        subprocess.run([str(PYTHON), "-c", snapshot.format(local=False)], check=True)
    subprocess.run([str(PYTHON), str(ROOT / "studio.py"), "probe", "--kokoro"], check=True)


if __name__ == "__main__":
    setup()
