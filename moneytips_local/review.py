"""Review speech from the delivered MP4 using local Whisper and FFmpeg."""
import difflib
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile


def words(value):
    return re.findall(r"[a-z0-9]+", value.lower().replace("’", "").replace("'", ""))


def spoken_integer(value):
    small = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    tens = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
    if value < 20:
        return small[value]
    if value < 100:
        return tens[value//10] + (" " + small[value%10] if value%10 else "")
    if value < 1000:
        return small[value//100] + " hundred" + (" " + spoken_integer(value%100) if value%100 else "")
    return str(value)


def spoken(value):
    # Whisper may split the tokens of a price, e.g. "$3 .60" for "$3.60".
    value = re.sub(r"(\d)\s+\.(\d)", r"\1.\2", value.lower())
    def currency(match):
        dollars, cents = int(match[1]), int(match[2] or 0)
        parts = []
        if dollars or not cents:
            parts.append(spoken_integer(dollars) + (" dollar" if dollars == 1 else " dollars"))
        if cents:
            parts.append(spoken_integer(cents) + (" cent" if cents == 1 else " cents"))
        return " and ".join(parts)
    value = re.sub(r"\$\s*(\d+)(?:\.(\d{2}))?", currency, value)
    value = re.sub(r"\b\d+\b", lambda match: spoken_integer(int(match[0])), value)
    return words(value)


@lru_cache(maxsize=1)
def whisper():
    from faster_whisper import WhisperModel
    return WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=6,
                        local_files_only=True)


def recognize(path):
    segments, _ = whisper().transcribe(str(path), language="en", beam_size=3,
                                    word_timestamps=True, condition_on_previous_text=False)
    return [(float(w.start), float(w.end), w.word.strip()) for seg in segments for w in (seg.words or [])]


def captions(scenes, starts, duration, recognized):
    result = []
    for scene, a, b in zip(scenes, starts, starts[1:] + [duration]):
        script = scene["speech"].split()
        found = [w for w in recognized if a <= (w[0]+w[1])/2 < b]
        expected = ["".join(words(w)) for w in script]
        actual = ["".join(words(w[2])) for w in found]
        anchors = {0: a, len(script): b}
        for block in difflib.SequenceMatcher(None, expected, actual, autojunk=False).get_matching_blocks():
            for k in range(block.size):
                anchors[block.a+k] = max(a, min(b, found[block.b+k][0]))
        times = sorted(anchors)
        def when(i):
            if i in anchors:
                return anchors[i]
            high = next(j for j in times if j > i)
            low = times[times.index(high)-1]
            return anchors[low] + (anchors[high]-anchors[low]) * (i-low)/(high-low)
        i = 0
        while i < len(script):
            j = i + 1
            while (j < len(script) and j-i < 6
                   and len(" ".join(script[i:j+1])) <= 44
                   and not script[j-1].endswith((".", "?", "!"))):
                j += 1
            result.append((when(i), when(j), " ".join(script[i:j])))
            i = j
    return result


def checked(command):
    return subprocess.run(command, capture_output=True, text=True, encoding="utf8",
                          errors="replace", check=True)


def audit(path, episode, starts, duration):
    specs = json.loads(checked(["ffprobe", "-v", "error", "-show_streams", "-of", "json",
                                str(path)]).stdout)["streams"]
    videos = [s for s in specs if s["codec_type"] == "video"]
    audios = [s for s in specs if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audios) != 1:
        raise ValueError(f"Expected one picture and one audio stream. Found {len(videos)} video and {len(audios)} audio.")
    video, audio = videos[0], audios[0]
    observed = recognize(path)
    if not observed:
        raise ValueError("Whisper detected no speech in the MP4.")
    # Measure both channels independently to catch muted or missing channels.
    levels = []
    for channel in ("FL", "FR"):
        log = checked(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
                       "-af", f"pan=mono|c0={channel},loudnorm=print_format=json",
                       "-f", "null", "-"]).stderr
        measurement = json.loads(re.search(r'\{\s*"input_i".*?\}', log, re.S)[0])
        levels.append((float(measurement["input_i"]), float(measurement["input_tp"])))
    matches = []
    for scene, a, b in zip(episode["scenes"], starts, starts[1:] + [duration]):
        actual = " ".join(w[2] for w in observed if a <= (w[0]+w[1])/2 < b)
        def missing_phrases(text):
            normalized = " " + " ".join(spoken(text)) + " "
            return [group for group in scene.get("listen_for", []) if not any(
                " " + " ".join(spoken(form)) + " " in normalized for form in group)]
        missing = missing_phrases(actual)
        if missing:
            # Timestamp rounding can assign the first currency token to the prior scene.
            # Decode this exact piece of the exported soundtrack independently.
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp_name:
                excerpt = Path(tmp_name) / "scene.wav"
                checked(["ffmpeg", "-v", "error", "-ss", str(a), "-i", str(path), "-t",
                         str(b-a), "-map", "0:a:0", "-ar", "16000", "-ac", "1", str(excerpt)])
                actual = " ".join(w[2] for w in recognize(excerpt))
                missing = missing_phrases(actual)
        similarity = difflib.SequenceMatcher(None, spoken(scene["speech"]), spoken(actual),
                                              autojunk=False).ratio()
        matches.append({"label": scene["label"], "agreement": round(similarity, 3),
                        "missing_key_phrases": missing, "transcript": actual})
    checks = {
        "vertical_h264": (video["codec_name"], video["width"], video["height"]) == ("h264", 1080, 1920),
        "stereo_aac": audio["codec_name"] == "aac" and audio["channels"] == 2,
        "ends_together": abs(float(audio["duration"])-float(video["duration"])) < .15,
        "audio_duration": abs(float(audio["duration"])-duration) < .15,
        "voice_level": all(math.isfinite(l) and -26 <= l <= -12 and -9 <= p <= -0.1 for l,p in levels),
        "balanced_channels": abs(levels[0][0]-levels[1][0]) < 1,
        "speech_every_scene": all(s["agreement"] >= .65 for s in matches),
        "key_phrases": not any(s["missing_key_phrases"] for s in matches),
        "speech_at_both_ends": observed[0][0] < 1.4 and duration-observed[-1][1] < 1.5,
    }
    return {"pass": all(checks.values()), "checks": checks, "seconds": round(duration, 2),
            "channel_lufs": [l for l, _ in levels], "channel_true_peak": [p for _, p in levels],
            "scene_reviews": matches}
