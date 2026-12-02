"""Real git for the tests that fake the process edge."""

from __future__ import annotations

import subprocess
from pathlib import Path

from tests.support.fakes.process import ProcessCall

PREVIEW = ("--preview-features", "malware-check,check-command")


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def git_for_real(call: ProcessCall) -> subprocess.CompletedProcess[str]:
    """Run the call for real, with the input that the caller gave, as the real process runner
    does. Output that is not UTF-8 is decoded with `errors="replace"`, as the real process runner
    decodes it, so that the diff of a file of any bytes reads the same."""
    return subprocess.run(
        call.argv,
        cwd=call.cwd,
        input=call.stdin if isinstance(call.stdin, str) else None,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def command_text(call: ProcessCall) -> str:
    """The command line of a call, without the preview flags that the runner adds to uv."""
    return " ".join(word for word in call.argv if word not in PREVIEW)
