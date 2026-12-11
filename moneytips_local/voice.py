"""Local speech engines. The Windows voice is explicitly selected for previews."""
import array
import json
import os
from pathlib import Path
import subprocess
import sys
import wave

from setup_gpu import MODELS, ROOT


def pico_speech(scenes, tmp):
    """Render each scene with the installed offline British English Pico voice."""
    model = MODELS / "pico"
    executable = model / "pico_say.exe"
    if not executable.is_file():
        raise RuntimeError("Run setup_pico.py from an x64 Visual Studio developer shell.")
    for index, scene in enumerate(scenes):
        result = subprocess.run([str(executable), "en-GB_ta.bin", "en-GB_kh0_sg.bin"],
                                input=scene["speech"].encode("utf8"), stdout=subprocess.PIPE,
                                check=True, cwd=model)
        with wave.open(str(tmp / f"{index}.wav"), "wb") as out:
            out.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            out.writeframes(result.stdout)
    return {"engine": "SVOX Pico", "provider": "CPU", "voice": "en-GB"}


def gpu_engine(profile_dir):
    import importlib
    sys.path.insert(0, str(ROOT / ".directml"))
    try:
        rt = importlib.import_module("onnxruntime")
        from kokoro_onnx import Kokoro
    except ImportError as error:
        raise RuntimeError("Local GPU speech dependencies are missing. Run Start_Money_Tips.cmd.") from error

    if "DmlExecutionProvider" not in rt.get_available_providers():
        raise RuntimeError("DirectML runtime is unavailable. Run Start_Money_Tips.cmd.")
    options = rt.SessionOptions()
    options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
    options.enable_mem_pattern = False
    options.enable_profiling = True
    options.profile_file_prefix = str(profile_dir / "gpu_profile")
    session = rt.InferenceSession(str(MODELS / "kokoro-v1.0.onnx"), options,
                                  providers=["DmlExecutionProvider", "CPUExecutionProvider"])
    session.disable_fallback()
    return Kokoro.from_session(session, str(MODELS / "voices-v1.0.bin")), session


def pcm_file(path, samples, rate):
    import numpy as np
    samples = np.asarray(samples, dtype=np.float32)
    if samples.ndim != 1 or not np.isfinite(samples).all() or not np.any(samples):
        raise ValueError("Invalid speech samples.")
    audio = np.rint(np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setparams((1, 2, rate, 0, "NONE", "NONE"))
        handle.writeframes(audio.tobytes())


def gpu_speech(scenes, tmp):
    engine, session = gpu_engine(tmp)
    for index, scene in enumerate(scenes):
        audio, rate = engine.create(scene["speech"], voice="bm_george", lang="en-gb", speed=1.10)
        pcm_file(tmp / f"{index}.wav", audio, rate)
        if index == 0:
            events = json.loads(Path(session.end_profiling()).read_text("utf8"))
            nodes = sum(event.get("args", {}).get("provider") == "DmlExecutionProvider"
                        for event in events)
            if not nodes:
                raise RuntimeError("No GPU kernel events measured. The GPU take was stopped.")
    return {"engine": "Kokoro", "voice": "bm_george", "provider": "DirectML",
            "gpu_kernel_events_first_scene": nodes}


def windows_preview(scenes, tmp):
    (tmp / "speech.json").write_text(json.dumps([s["speech"] for s in scenes]), "utf-8-sig")
    command = """
    $ErrorActionPreference = 'Stop'
    Add-Type -AssemblyName System.Speech
    $lines = Get-Content -LiteralPath 'speech.json' -Raw -Encoding UTF8 | ConvertFrom-Json
    $engine = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $engine.SelectVoice('Microsoft Zira Desktop')
    $engine.Rate = 1
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $engine.SetOutputToWaveFile((Join-Path $env:MONEYTIPS_WORK "$i.wav"))
        $engine.Speak($lines[$i])
        $engine.SetOutputToNull()
    }
    $engine.Dispose()
    """
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                   check=True, cwd=tmp, env=dict(os.environ, MONEYTIPS_WORK=str(tmp)))
    return {"engine": "Microsoft Zira Desktop", "provider": "CPU", "preview": True}


def join_audio(scenes, tmp):
    starts = []
    blocks = []
    total = 0
    rate = None
    for index in range(len(scenes)):
        with wave.open(str(tmp / f"{index}.wav"), "rb") as take:
            if take.getnchannels() != 1 or take.getsampwidth() != 2:
                raise ValueError("Speech must be 16 bit mono PCM.")
            if rate and rate != take.getframerate():
                raise ValueError("Speech sample rate changed.")
            rate = take.getframerate()
            data = array.array("h", take.readframes(take.getnframes()))
        audible = [i for i, value in enumerate(data) if abs(value) > 160]
        if not audible:
            raise ValueError(f"Scene {index + 1} has no speech.")
        data = data[max(0, audible[0] - rate // 16):audible[-1] + rate // 10]
        data.extend([0] * (rate // 6))
        starts.append(total / rate)
        blocks.append(data.tobytes())
        total += len(data)
    with wave.open(str(tmp / "voice.wav"), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", "NONE"))
        out.writeframes(b"".join(blocks))
    return starts, total / rate
