"""Checks of `devops repos onboard` with the real program copier: the files that Copier writes only
when they are absent (#7873)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.core.process import run_subprocess
from devops_cli.github.onboard.baseline import render_baseline
from devops_cli.github.session import get_github_session
from tests.support.fakes.github import GitHubApiFake, route_file


@pytest.mark.live("copier")
def test_copier_names_the_files_that_it_writes_only_when_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, github_api: GitHubApiFake
) -> None:
    """Copier applies `_skip_if_exists` itself, also a pattern that holds an answer (#7873)."""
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

    assert baseline.repository_owned == {"version.txt", "notes/own.md"}
    assert (baseline.files["version.txt"], baseline.files["README.md"]) == (
        "0.0.0\n",
        "# readme\n",
    )
