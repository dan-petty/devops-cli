"""Run the `gitleaks-domain` pre-push hook of `.pre-commit-config.yaml` (#11594).

The test support reads the script and runs it as pre-commit runs a `language: unsupported` hook with
no file names, but with no time limit, so no result depends on the speed of the host. The read of the repository's config lives here, not in a test module (#6060).
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml

from tests.support.paths import REPO_ROOT

# The `gitleaks` finds nothing and keeps the texts that it reads. The `git` ends itself with a signal
# for one `git log`, and starts the real git for each other call.
_PROGRAMS = {
    "gitleaks": '#!/bin/sh\n[ "$1" = stdin ] || exit 0\ncat >>"$SCANNED_TEXTS"\necho "[]"\n',
    "git": """#!/bin/sh
case "$*" in log\\ *"--format=$KILLED_LOG"*) kill -9 $$ ;; esac
exec "$REAL_GIT" "$@"
""",
}


def run_gitleaks_domain_hook(
    repo: Path, to_ref: str, *, killed_log: str = "no format"
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run the hook in `repo` for a push of `to_ref`, and return its result and the scanned lines.

    A `git log` ends with a signal when its `--format` starts with `killed_log`.
    """
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = (hook for source in config["repos"] for hook in source["hooks"])
    hook = next(hook for hook in hooks if hook["id"] == "gitleaks-domain")
    entry = shlex.split(str(hook["entry"]))
    with tempfile.TemporaryDirectory() as folder:
        programs = Path(folder) / "programs"
        programs.mkdir()
        for name, text in _PROGRAMS.items():
            (programs / name).write_text(text, encoding="utf-8")
            (programs / name).chmod(0o755)
        rules, texts = Path(folder) / "domain.toml", Path(folder) / "texts"
        rules.write_text("rules = []\n", encoding="utf-8")
        texts.touch()
        env = {
            **os.environ,
            "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}",
            "REAL_GIT": str(shutil.which("git")),
            "KILLED_LOG": killed_log,
            "SCANNED_TEXTS": str(texts),
            "GITLEAKS_DOMAIN_CONFIG": str(rules),
            "PRE_COMMIT_TO_REF": to_ref,
            "PRE_COMMIT_REMOTE_BRANCH": "refs/heads/topic",
        }
        result = subprocess.run(
            [*entry[entry.index("sh") :], *map(str, hook["args"])],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        return result, texts.read_text(encoding="utf-8").splitlines()
