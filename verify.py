"""Run numerical tests, replay the briefing and check the bundled dashboard offline."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RENEWALS = ROOT / "renewals"


def run_node(script, **kwargs):
    source = "\n".join(
        (RENEWALS / filename).read_text(encoding="utf-8")
        for filename in ("engine.js", script)
    )
    return subprocess.run(
        ["node"], cwd=RENEWALS, input=source, text=True, check=True, **kwargs
    )


def main():
    py = [sys.executable, "-B"]
    for folder in ("renewals", "offers"):
        subprocess.run(py + ["-m", "unittest", "discover"], cwd=ROOT / folder, check=True)
    run_node("engine.test.js")
    snapshot = run_node("snapshot.js", capture_output=True)
    if json.loads(snapshot.stdout) != json.loads((RENEWALS / "snapshot.json").read_text(encoding="utf-8")):
        raise SystemExit("The checked-in renewal evidence differs from the engine replay.")
    subprocess.run(
        py + ["review.py", "snapshot.json", "proposal.json", "--role", "cfo", "--on", "2026-12-17"],
        cwd=RENEWALS, check=True,
    )
    subprocess.run(py + ["build.py", "--check"], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
