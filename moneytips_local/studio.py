"""Render a Money Tips episode with local speech and review the exported audio."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from graphics import subtitles
from review import audit, captions, recognize
from setup_gpu import ROOT, hash_file
from voice import NEURAL_VOICES, george_recording, gpu_speech, windows_preview, join_audio


def encoder():
    nvenc = ["-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq", "-rc", "vbr",
             "-cq", "20", "-b:v", "0"]
    probe = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                            "color=s=1080x1920:r=30:d=0.1", *nvenc, "-f", "null", "-"],
                           capture_output=True)
    return nvenc if probe.returncode == 0 else [
        "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "20"]


def render(source, preview=False, *, voice=None, recording=None):
    if sum([preview, voice is not None, recording is not None]) > 1:
        raise ValueError("Select one narration source.")
    source_hash = hash_file(source)
    episode = json.loads(source.read_text("utf-8-sig"))
    if not re.fullmatch("[a-z0-9_]{1,64}", episode["id"]):
        raise ValueError("Invalid episode ID.")
    scenes = episode["scenes"]
    mode = "windows_preview" if preview else ("george" if recording else "kokoro")
    dest = ROOT / "out" / episode["id"] / mode
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp_name:
        tmp = Path(tmp_name)
        if recording:
            info = george_recording(scenes, tmp, recording)
        elif preview:
            info = windows_preview(scenes, tmp)
        else:
            info = gpu_speech(scenes, tmp, voice=voice or "bm_george")
        starts, duration = join_audio(scenes, tmp)
        print("Aligning captions with the local recording.", flush=True)
        transcript = recognize(tmp / "voice.wav")
        if not transcript:
            raise RuntimeError("No speech in narration.")
        cues = captions(scenes, starts, duration, transcript)
        subtitles(episode, starts, duration, cues, tmp / "picture.ass")
        filename = episode["id"] + ("_preview" if preview else "") + ".mp4"
        codec = encoder()
        print(f"Rendering animation with {codec[1]} and muxing narration.", flush=True)
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               "color=c=0x14342E:s=1080x1920:r=30", "-i", "voice.wav",
               "-map", "0:v:0", "-map", "1:a:0", "-vf", "ass=picture.ass",
               "-af", "loudnorm=I=-16:TP=-2:LRA=7", "-ar", "48000", "-ac", "2",
               *codec,
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{duration:.5f}",
               "-movflags", "+faststart", filename]
        subprocess.run(cmd, cwd=tmp, check=True)
        print("Checking both channels and transcribing the finished MP4.", flush=True)
        report = audit(tmp / filename, episode, starts, duration)
        report.update(voice=info, video_encoder=codec[1], account="@moneytips182", published=False,
                      sha256=hash_file(tmp / filename), source_sha256=source_hash)
        if not report["pass"]:
            issue = dest / ("review_failed_" + report["sha256"][:16] + ".json")
            issue.write_text(json.dumps(report, indent=2), encoding="utf8")
            raise RuntimeError("Export failed review. See " + str(issue))
        # Unique bundles allow parallel/repeated exports without mixing captions and media.
        key = hashlib.sha256((report["source_sha256"]+report["sha256"]).encode()).hexdigest()[:16]
        bundle = dest / key
        stage = tmp / "deliverable"
        stage.mkdir()
        (tmp / filename).replace(stage / filename)
        (stage / "review.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        (stage / "caption.txt").write_text(episode["caption"]+"\n", encoding="utf8")
        try:
            stage.rename(bundle)
        except OSError:
            if not bundle.is_dir() or hash_file(bundle / filename) != report["sha256"]:
                raise
        print(str(bundle / filename), flush=True)
        return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["probe", "render", "audition"])
    parser.add_argument("--episode", type=Path, default=ROOT / "gas_detour.json")
    voices = parser.add_mutually_exclusive_group()
    voices.add_argument("--windows-preview", action="store_true", help="Use the built in local voice for a preview.")
    voices.add_argument("--voice", choices=NEURAL_VOICES, help="Select a local Kokoro voice. Default: bm_george.")
    voices.add_argument("--recording", type=Path, help="Timing JSON and companion WAV for an ElevenLabs George take.")
    args = parser.parse_args()
    if args.action == "audition":
        if args.recording or args.windows_preview or args.voice:
            parser.error("The audition compares both local Kokoro voices.")
        episode = json.loads(args.episode.read_text("utf-8-sig"))
        scene = episode["scenes"][0]
        dest = ROOT / "out" / "voice_audition"
        dest.mkdir(parents=True, exist_ok=True)
        for voice in NEURAL_VOICES:
            with tempfile.TemporaryDirectory(dir=dest) as tmp:
                info = gpu_speech([scene], Path(tmp), voice=voice)
                sample = dest / f"{voice}.wav"
                (Path(tmp) / "0.wav").replace(sample)
                print(f"{sample} ({info['provider']})", flush=True)
    elif args.action == "probe":
        with tempfile.TemporaryDirectory() as tmp:
            if args.recording:
                episode = json.loads(args.episode.read_text("utf-8-sig"))
                info = george_recording(episode["scenes"], Path(tmp), args.recording)
            elif args.windows_preview:
                info = windows_preview([{"speech": "Would you drive twelve extra miles for cheaper gas?"}], Path(tmp))
            else:
                info = gpu_speech([{"speech": "Would you drive twelve extra miles for cheaper gas?"}],
                                  Path(tmp), voice=args.voice or "bm_george")
            print(json.dumps(info, indent=2))
    else:
        render(args.episode, args.windows_preview, voice=args.voice, recording=args.recording)


if __name__ == "__main__":
    main()
