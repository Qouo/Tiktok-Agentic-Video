"""Local speech engines. The Windows voice is explicitly selected for previews."""
import array
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import wave

from setup_gpu import MODELS, ROOT

GEORGE_ID = "JBFqnCBsd6RMkjVDRZzb"
NEURAL_VOICES = {"bm_george": "en-gb", "af_heart": "en-us"}


def george_recording(scenes, tmp, timing_file):
    """Import a timestamped ElevenLabs take in the studio's existing narration format."""
    if not timing_file.is_file():
        raise FileNotFoundError(f"An ElevenLabs George recording is required. Missing {timing_file}")
    timing = json.loads(timing_file.read_text("utf-8-sig"))
    source = timing.get("source", {})
    if source.get("voice_id") != GEORGE_ID:
        raise ValueError("This recording does not identify the Tess rental counter voice.")
    if source.get("lines") != [s["speech"] for s in scenes]:
        raise ValueError("This George recording belongs to a different script.")
    durations = timing.get("scene_durations", [])
    if len(durations) != len(scenes) or not all(math.isfinite(x) and x > 0 for x in durations):
        raise ValueError("Invalid scene durations in the George recording.")
    with wave.open(str(timing_file.with_suffix(".wav")), "rb") as audio:
        rate = audio.getframerate()
        frames = audio.getnframes()
        if audio.getnchannels() != 1 or audio.getsampwidth() != 2 or abs(sum(durations)*rate-frames) > rate*.05:
            raise ValueError("The WAV format or duration does not match its timing file.")
        elapsed = 0.0
        for i, seconds in enumerate(durations):
            elapsed += seconds
            end = frames if i == len(scenes)-1 else round(elapsed*rate)
            size = end - audio.tell()
            if size <= 0:
                raise ValueError("Empty George recording scene.")
            samples = audio.readframes(size)
            if len(samples) != size*2:
                raise ValueError("Truncated George recording.")
            with wave.open(str(tmp / f"{i}.wav"), "wb") as out:
                out.setparams((1, 2, rate, 0, "NONE", "NONE"))
                out.writeframes(samples)
    return {"engine": "ElevenLabs", "voice": "George", "voice_id": GEORGE_ID,
            "model": source.get("model"), "provider": "recorded audio"}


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


def neural_engine(profile_dir, prefer_gpu):
    import importlib
    runtime_path = str(ROOT / ".directml")
    if runtime_path not in sys.path:
        sys.path.insert(0, runtime_path)
    try:
        rt = importlib.import_module("onnxruntime")
        from kokoro_onnx import Kokoro
    except ImportError as error:
        raise RuntimeError("Local GPU speech dependencies are missing. Run Start_Money_Tips.cmd.") from error

    use_gpu = prefer_gpu and "DmlExecutionProvider" in rt.get_available_providers()
    options = rt.SessionOptions()
    options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
    options.enable_mem_pattern = False
    options.enable_profiling = use_gpu
    options.profile_file_prefix = str(profile_dir / "gpu_profile")
    providers = ["DmlExecutionProvider", "CPUExecutionProvider"] if use_gpu else ["CPUExecutionProvider"]
    session = rt.InferenceSession(str(MODELS / "kokoro-v1.0.onnx"), options, providers=providers)
    session.disable_fallback()
    return Kokoro.from_session(session, str(MODELS / "voices-v1.0.bin")), session, use_gpu


def pcm_file(path, samples, rate):
    import numpy as np
    samples = np.asarray(samples, dtype=np.float32)
    if samples.ndim != 1 or not np.isfinite(samples).all() or not np.any(samples):
        raise ValueError("Invalid speech samples.")
    audio = np.rint(np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setparams((1, 2, rate, 0, "NONE", "NONE"))
        handle.writeframes(audio.tobytes())


def gpu_speech(scenes, tmp, *, voice="bm_george"):
    language = NEURAL_VOICES[voice]
    for prefer_gpu in (True, False):
        try:
            engine, session, use_gpu = neural_engine(tmp, prefer_gpu)
            nodes = 0
            for index, scene in enumerate(scenes):
                audio, rate = engine.create(scene["speech"], voice=voice, lang=language, speed=1.0)
                pcm_file(tmp / f"{index}.wav", audio, rate)
                if use_gpu and index == 0:
                    events = json.loads(Path(session.end_profiling()).read_text("utf8"))
                    nodes = sum(e.get("args", {}).get("provider") == "DmlExecutionProvider" for e in events)
            return {"engine": "Kokoro", "voice": voice, "provider": "DirectML" if nodes else "CPU",
                    "speed": 1.0, "gpu_kernel_events_first_scene": nodes}
        except Exception as error:
            if not prefer_gpu or not type(error).__module__.startswith("onnxruntime"):
                raise
            print("GPU inference failed. Retrying with the same Kokoro voice on the CPU.", flush=True)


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
