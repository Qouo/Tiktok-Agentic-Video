import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import fork_project
from review import audit, spoken
from voice import GEORGE_ID, george_recording


class MoneyTipsWorkflow(unittest.TestCase):
    def test_george_import_refuses_a_different_voice_or_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = Path(tmp) / "narration.json"
            scenes = [{"speech": "Hello."}]
            for voice, lines in [("pico", ["Hello."]), (GEORGE_ID, ["Another episode."])]:
                meta.write_text(json.dumps({"source": {"voice_id": voice, "lines": lines}}))
                with self.assertRaises(ValueError):
                    george_recording(scenes, Path(tmp), meta)

    def test_default_production_requests_the_local_british_voice(self):
        import studio
        with tempfile.TemporaryDirectory() as tmp:
            brief = Path(tmp) / "example.json"
            brief.write_text(json.dumps({"id": "example", "scenes": [{"speech": "Hello."}]}))
            with patch.object(studio, "ROOT", Path(tmp)), patch.object(studio, "gpu_speech",
                      side_effect=RuntimeError("neural voice requested")) as synth:
                with self.assertRaisesRegex(RuntimeError, "neural voice requested"):
                    studio.render(brief)
            self.assertEqual(synth.call_args.kwargs["voice"], "bm_george")

    def test_silent_picture_export_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            silent = Path(tmp)/"silent.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=160x240:d=0.2",
                            "-an", "-c:v", "libx264", str(silent)], check=True)
            with self.assertRaisesRegex(ValueError, "0 audio"):
                audit(silent, {}, [], .2)

    def test_critical_prices_in_spoken_form(self):
        self.assertEqual(spoken("$3 .40"), spoken("three dollars and forty cents"))
        self.assertEqual(spoken("$0.20"), spoken("twenty cents"))
        self.assertNotEqual(spoken("340"), spoken("three dollars and forty cents"))
        self.assertNotEqual(spoken("$3.60"), spoken("$3.40"))

    def test_fork_publishes_only_the_adaptation_and_preserves_upstream(self):
        git = fork_project.run
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = Path(tmp)
            upstream, remote = base/"upstream", base/"fork"
            git("git", "init", "-b", "main", str(upstream))
            (upstream/"workflows").mkdir()
            (upstream/"workflows"/"__init__.py").touch()
            (upstream/"README.md").write_text("Upstream project\n", encoding="utf8")
            git("git", "add", ".", cwd=upstream)
            git("git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                "commit", "-m", "Fixture", cwd=upstream)
            original = git("git", "rev-parse", "HEAD", cwd=upstream)
            shutil.copytree(upstream, remote)

            def transport(*args, cwd=None):
                if args[:2] == ("git", "ls-remote"):
                    ref = "refs/heads/" + fork_project.BRANCH
                    sha = git("git", "for-each-ref", "--format=%(objectname)", ref, cwd=remote)
                    return f"{sha}\t{ref}" if sha else ""
                if args[:2] == ("git", "push"):
                    objects = Path(cwd)/".git/objects"
                    for obj in objects.glob("*/*"):
                        target = remote/".git/objects"/obj.relative_to(objects)
                        if obj.is_file() and not target.exists():
                            target.parent.mkdir(exist_ok=True)
                            shutil.copyfile(obj, target)
                    sha = git("git", "rev-parse", "HEAD", cwd=cwd)
                    return git("git", "update-ref", "refs/heads/"+fork_project.BRANCH, sha, cwd=remote)
                if args[0] != "gh":
                    return git(*args, cwd=cwd)
                if args[1:3] == ("repo", "clone"):
                    shutil.copytree(remote, args[4])
                    return ""
                if args[1:3] == ("repo", "fork"):
                    return ""
                return {".login": "localtest", ".id": "123", ".parent.full_name":fork_project.UPSTREAM}[args[-1]]

            with patch.object(fork_project, "run", transport), contextlib.redirect_stdout(io.StringIO()):
                fork_project.main()
                first = git("git", "rev-parse", fork_project.BRANCH, cwd=remote)
                fork_project.main()
            self.assertEqual(first, git("git", "rev-parse", fork_project.BRANCH, cwd=remote))
            self.assertEqual(original, git("git", "rev-parse", "main", cwd=remote))
            files = git("git", "ls-tree", "-r", "--name-only", fork_project.BRANCH, cwd=remote).splitlines()
            self.assertEqual(set(files), {"README.md","workflows/__init__.py","workflows/moneytips.py"}
                             | {"moneytips_local/"+f for f in fork_project.FILES})
            working = remote
            git("git", "switch", fork_project.BRANCH, cwd=working)
            import sys
            result = subprocess.run([sys.executable, "-m", "workflows.moneytips", "--help"],
                                    cwd=working, check=True, capture_output=True, text=True)
            self.assertIn("render", result.stdout)

    def test_parking_brief_uses_a_shared_price_scale(self):
        brief = json.loads((fork_project.ROOT/"parking_pass.json").read_text("utf8"))
        for scene in brief["scenes"]:
            items = scene["items"]
            amounts = [int(i["label"].split("$")[1]) for i in items]
            self.assertAlmostEqual(items[0]["share"]/items[1]["share"], amounts[0]/amounts[1], delta=.02)


if __name__ == "__main__":
    unittest.main()
