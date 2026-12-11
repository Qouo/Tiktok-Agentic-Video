"""Create the GitHub fork and publish only this adaptation on a dedicated branch."""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
UPSTREAM = "Vanszs/Tiktok-Agentic-Video"
BRANCH = "moneytips/local"
FILES = ("README.md", ".gitignore", "Start_Money_Tips.cmd", "Fork_Money_Tips.cmd",
         "setup_gpu.py", "studio.py", "voice.py", "review.py", "graphics.py",
         "gas_detour.json", "parking_pass.json", "research.json", "editor.py", "fork_project.py",
         "test_workflow.py", "setup_pico.py", "pico_say.c", "voice_audition.html")


def run(*args, cwd=None):
    result = subprocess.run(args, cwd=cwd, text=True, encoding="utf8", capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "Command failed")
    return result.stdout.strip()


def main():
    login = run("gh", "api", "user", "--jq", ".login")
    print("Creating or locating the fork for", login, flush=True)
    run("gh", "repo", "fork", UPSTREAM, "--clone=false", "--remote=false")
    # Resolve by parent, including forks that were renamed.
    # The REST default works for most accounts. Ask GitHub for owned forks if renamed.
    repo = login + "/" + UPSTREAM.split("/")[1]
    for attempt in range(8):
        try:
            parent = run("gh", "api", "repos/" + repo, "--jq", ".parent.full_name")
            if parent.casefold() == UPSTREAM.casefold():
                break
        except RuntimeError:
            pass
        candidates = run("gh", "repo", "list", login, "--fork", "--limit", "1000",
                         "--json", "nameWithOwner,parent")
        match = next((r for r in json.loads(candidates) if
                      (r.get("parent") or {}).get("nameWithOwner", "").casefold() == UPSTREAM.casefold()), None)
        if match:
            repo = match["nameWithOwner"]
            break
        time.sleep(2)
    else:
        raise RuntimeError("Could not verify the owner and parent of the fork.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        clone = Path(tmp) / "fork"
        run("gh", "repo", "clone", repo, str(clone))
        exists = run("git", "ls-remote", "--heads", "origin", "refs/heads/" + BRANCH, cwd=clone)
        if exists:
            run("git", "switch", BRANCH, cwd=clone)
        else:
            run("git", "switch", "-c", BRANCH, cwd=clone)
        dest = clone / "moneytips_local"
        dest.mkdir(exist_ok=True)
        for name in FILES:
            shutil.copyfile(ROOT / name, dest / name)
        workflow = clone / "workflows" / "moneytips.py"
        workflow.write_text('"""Money Tips local production entry point."""\n'
                            'from pathlib import Path\nimport runpy\nimport sys\n\n'
                            'if __name__ == "__main__":\n'
                            '    root = Path(__file__).resolve().parents[1] / "moneytips_local"\n'
                            '    sys.path.insert(0, str(root))\n'
                            '    runpy.run_path(str(root / "studio.py"), run_name="__main__")\n',
                            encoding="utf8")
        readme = clone / "README.md"
        original = readme.read_text("utf-8-sig")
        if "moneytips_local/README.md" not in original:
            readme.write_text("## Money Tips local edition\n\n"
                              "Start with [the Money Tips workflow](moneytips_local/README.md) "
                              "for local production with zero API charges.\n\n" + original, encoding="utf8")
        run("git", "add", "--", "README.md", "workflows/moneytips.py", "moneytips_local", cwd=clone)
        if run("git", "diff", "--cached", "--name-only", cwd=clone):
            if exists:
                raise RuntimeError("The adaptation branch already contains a different version. "
                                   "Its existing work is safe. Review the changes before updating it.")
            ident = run("gh", "api", "user", "--jq", ".id")
            run("git", "-c", "user.name=" + login, "-c",
                f"user.email={ident}+{login}@users.noreply.github.com", "commit", "-m",
                "Add local Money Tips production and exported audio review", cwd=clone)
            run("git", "push", "origin", "HEAD:refs/heads/" + BRANCH, cwd=clone)
        commit = run("git", "rev-parse", "HEAD", cwd=clone)
        remote = run("git", "ls-remote", "--heads", "origin", "refs/heads/" + BRANCH, cwd=clone)
        if remote.split()[0] != commit:
            raise RuntimeError("Could not verify the remote commit.")
        print(f"https://github.com/{repo}/tree/{BRANCH}\n{commit}")


if __name__ == "__main__":
    main()
