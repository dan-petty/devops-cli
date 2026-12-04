"""Checks of `devops repos onboard` with the real program copier: the render of the baseline."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.core.process import run_subprocess
from devops_cli.github.onboard.baseline import render_baseline
from devops_cli.github.session import get_github_session
from tests.support.fakes.github import GitHubApiFake, route_file


@pytest.mark.live("copier")
def test_the_baseline_holds_each_file_that_copier_renders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, github_api: GitHubApiFake
) -> None:
    """The baseline holds each rendered file, also a file of `_skip_if_exists` and a path that
    holds an answer: the rule that a held file stays is the rule of row 9 (#8334)."""
    source = tmp_path / "template"
    for path, text in {
        "copier.yml": (
            "folder:\n  type: str\n  default: notes\n"
            '_skip_if_exists:\n  - version.txt\n  - "{{ folder }}/*.md"\n'
        ),
        "{{ _copier_conf.answers_file }}.jinja": "{{ _copier_answers|to_nice_yaml -}}\n",
        "github/repository.yaml": "{}\n",
        "version.txt": "0.0.0\n",
        "notes/own.md": "# notes\n",
        "README.md": "# readme\n",
    }.items():
        target = source / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, "utf-8")
    for args in (
        ("init", "-b", "main"),
        ("add", "."),
        ("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", "v1"),
        ("tag", "v1.0.0"),
    ):
        run_subprocess(["git", "-C", str(source), *args], check=True)
    # The clone of the render reads the local template in place of GitHub.
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{source.as_uri()}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "https://github.com/example-org/templates.git")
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
