"""Demo of docs/explain/01_run_it.md: the two `make` refusals that stop BEFORE docker or any port.

Usage: python3 docs/explain/tools/run_it_demo.py
Runs `make run` and `make run SIM=bogus` in this repo. Both end in a FAILED line at parse time, so no
container, no port, no download and no sim are touched. `make run SIM=mujoco` is NOT run here (it needs docker).
"""
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]  # the repo root (this file is docs/explain/tools/)
CASES = [["make", "run"], ["make", "run", "SIM=bogus"]]  # no SIM = the real robot; bogus SIM = a typo


def last_lines(text, count):
    """The last `count` non-empty lines of a text (the verdict is the last one)."""
    return [line for line in text.splitlines() if line.strip()][-count:]


def main():
    """Run each refusing command, print the exit code and the last lines (repo path shortened)."""
    for words in CASES:
        done = subprocess.run(words, cwd=REPO, capture_output=True, text=True, timeout=120, check=False)
        print("$", " ".join(words), "-> exit", done.returncode)
        # the verdict line goes to stdout, make's own error line to stderr: show both, in that order
        for line in last_lines(done.stdout, 1) + last_lines(done.stderr, 1):
            print("   ", line.replace(str(REPO.parent), "<workdir>").replace(str(REPO), "<repo>")[:230])


if __name__ == "__main__":
    main()
