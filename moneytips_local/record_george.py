"""Record one complete episode with ElevenLabs George using included commercial credits."""
import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.request import Request, urlopen
import wave

from setup_gpu import ROOT
from voice import GEORGE_ID

MODEL = "eleven_multilingual_v2"
RATE = 24000


def included_credits(plan, text):
    if not plan.get("tier") or plan["tier"].lower() in ("free", "trial"):
        raise RuntimeError("Commercial narration needs an existing paid ElevenLabs plan.")
    if not (plan.get("max_credit_limit_extension") == 0 or plan.get("can_extend_character_limit") is False):
        raise RuntimeError("Usage based billing must be off to guarantee zero additional charges.")
    if plan["character_limit"] - plan["character_count"] < len(text):
        raise RuntimeError("Insufficient included credits for the complete recording.")


def api(endpoint, key, payload=None):
    request = Request("https://api.elevenlabs.io/v1/" + endpoint,
                      data=json.dumps(payload).encode("utf8") if payload else None,
                      headers={"xi-api-key": key, "Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        return json.load(response)


def take_path(episode):
    if not re.fullmatch("[a-z0-9_]{1,64}", episode["id"]):
        raise ValueError("Invalid episode ID.")
    lines = [s["speech"] for s in episode["scenes"]]
    if not lines or not all(isinstance(x, str) and x.strip() for x in lines):
        raise ValueError("Every scene needs narration.")
    identity = {"voice_id": GEORGE_ID, "model": MODEL, "lines": lines}
    digest = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()[:24]
    return ROOT / "out" / episode["id"] / "takes" / digest / "narration.json"


def record(episode):
    timing = take_path(episode)
    dest = timing.parent
    if timing.is_file() and timing.with_suffix(".wav").is_file():
        return timing
    lines = [s["speech"] for s in episode["scenes"]]
    script = " ".join(lines)
    identity = {"voice_id": GEORGE_ID, "model": MODEL, "lines": lines}
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("Set ELEVENLABS_API_KEY for recording, or supply a saved George take.")
    included_credits(api("user/subscription", key), script)
    dest.parent.mkdir(parents=True, exist_ok=True)
    lock = dest.with_suffix(".lock")
    with lock.open("x") as marker:
        marker.write("Recording submitted. Check ElevenLabs history before retrying an interrupted request.")
    # Never automatically resubmit a paid request after an ambiguous failure.
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        temp = Path(work)
        stage = temp / "take"
        stage.mkdir()
        result = api(f"text-to-speech/{GEORGE_ID}/with-timestamps?output_format=pcm_24000", key,
                     {"text": script, "model_id": MODEL})
        pcm = base64.b64decode(result["audio_base64"], validate=True)
        align = result["alignment"]
        times = align["character_start_times_seconds"]
        if not pcm or len(pcm) % 2 or "".join(align["characters"]) != script or len(times) != len(script):
            raise ValueError("The timestamped recording does not match the script.")
        boundaries = [0.0]
        index = 0
        for line in lines[:-1]:
            index += len(line) + 1
            boundaries.append(times[index])
        boundaries.append(len(pcm) / (2*RATE))
        durations = [b-a for a, b in zip(boundaries, boundaries[1:])]
        if not all(math.isfinite(d) and d > 0 for d in durations):
            raise ValueError("Invalid scene boundaries in recording.")
        with wave.open(str(stage / "narration.wav"), "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "NONE"))
            wav.writeframes(pcm)
        (stage / "narration.json").write_text(json.dumps({"source": identity, "scene_durations": durations}),
                                               encoding="utf8")
        stage.rename(dest)
    lock.unlink()
    return timing


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    print(record(json.loads(parser.parse_args().episode.read_text("utf-8-sig"))))
