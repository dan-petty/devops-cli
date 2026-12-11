"""Checks of `devops repos onboard` baseline rendering across the `copier` process edge (#8334, #8639)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from devops_cli.github.onboard.baseline import render_baseline
from devops_cli.github.session import get_github_session
from tests.support.fakes.github import GitHubApiFake, route_file
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake


def test_the_baseline_holds_each_file_that_copier_renders(
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The baseline holds each rendered file, also a file of `_skip_if_exists` and a path that
    holds an answer: the rule that a held file stays is the rule of row 9 (#8334)."""
    rendered_files = {
        ".copier-answers.yml": "_commit: v1.0.0\nfolder: notes\n",
        "github/repository.yaml": "{}\n",
        "version.txt": "0.0.0\n",
        "notes/own.md": "# notes\n",
        "README.md": "# readme\n",
    }
    real_which = shutil.which

    def _which(cmd: str, *args: Any, **kwargs: Any) -> str | None:
        if cmd == "copier":
            return "/usr/bin/copier"
        return real_which(cmd, *args, **kwargs)

    monkeypatch.setattr(shutil, "which", _which)

    def _fake_copier(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        dest = Path(call.argv[-1])
        for rel_path, text in rendered_files.items():
            target = dest / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return subprocess.CompletedProcess(list(call.argv), 0, stdout="", stderr="")

    process_fake.answer(
        lambda call: Path(call.argv[0]).name == "copier",
        ProcessAnswer(side_effect=_fake_copier),
    )
    route_file(
        github_api,
        "example-org/templates",
        "templates/github-repository.schema.json",
        "v1.0.0",
        "{}",
    )

    baseline = render_baseline(get_github_session(), "example-org/templates", "app", "v1.0.0", {})

    assert {
        path: baseline.files[path] for path in ("version.txt", "notes/own.md", "README.md")
    } == {
        "version.txt": "0.0.0\n",
        "notes/own.md": "# notes\n",
        "README.md": "# readme\n",
    }
