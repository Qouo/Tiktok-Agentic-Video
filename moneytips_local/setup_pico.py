"""Install the offline CPU voice from an x64 Visual Studio developer prompt."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

from setup_gpu import MODELS, ROOT


REVISION = "6ebb082b6c72f3efd2e2bd7b6206416ac5b3044a"
REPOSITORY = "https://github.com/alexoloopios/pico-sapi5.git"


def install(source=None):
    compiler = shutil.which("cl.exe")
    if not compiler:
        raise RuntimeError("Run setup_pico.py from an x64 Visual Studio Native Tools Command Prompt.")
    target = MODELS / "pico"
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target) as temp_name:
        build = Path(temp_name)
        if source is None:
            source = build / "source"
            subprocess.run(["git", "init", "--quiet", str(source)], check=True)
            subprocess.run(["git", "fetch", "--depth", "1", REPOSITORY, REVISION], cwd=source, check=True)
            subprocess.run(["git", "checkout", "--quiet", "--detach", REVISION], cwd=source, check=True)
        source = Path(source).resolve()
        include = source / "third_party" / "pico" / "lib"
        binary = build / "pico_say.exe"
        subprocess.run([compiler, "/nologo", "/std:c11", "/O2", "/MT", "/W0", "/DPICO_STATIC",
                        "/D_CRT_SECURE_NO_WARNINGS", f"/I{include}", f"/Fe:{binary}",
                        str(ROOT / "pico_say.c"), *map(str, sorted(include.glob("*.c")))],
                       cwd=build, check=True)
        for file in ("en-GB_kh0_sg.bin", "en-GB_ta.bin"):
            shutil.copyfile(source / "lang" / file, build / file)
        shutil.copyfile(source / "third_party" / "pico" / "NOTICE", build / "NOTICE")
        result = subprocess.run([str(binary), "en-GB_ta.bin", "en-GB_kh0_sg.bin"],
                                cwd=build, input=b"Money tips.", stdout=subprocess.PIPE, check=True)
        if len(result.stdout) < 1000 or not any(result.stdout):
            raise RuntimeError("The offline voice produced no usable speech.")
        for file in ("en-GB_kh0_sg.bin", "en-GB_ta.bin", "NOTICE", "pico_say.exe"):
            (build / file).replace(target / file)
    print("Installed the offline Pico voice in", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, help="Use an existing Windows Pico source checkout.")
    install(parser.parse_args().source_dir)
