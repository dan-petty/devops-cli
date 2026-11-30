"""Checks of `devops repos onboard` with the real program copier: an update after onboarding writes
over differing files (#7411), and the files that Copier writes only when they are absent (#7873)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from devops_cli.core.process import run_subprocess
from devops_cli.github.onboard.baseline import render_baseline
from devops_cli.github.session import get_github_session
from tests.support.fakes.github import GitHubApiFake, route_file


@pytest.mark.live("copier")
def test_copier_update_has_no_conflict_when_kept_file_was_written_by_template_row(
    tmp_path: Path,
) -> None:
    """Writing rendered template text over differing `.github/labels.yml` avoids conflict markers on `copier update` (#7411)."""
    copier_bin = shutil.which("copier")
    assert copier_bin is not None

    template_dir = tmp_path / "template"
    template_dir.mkdir()
    (template_dir / "copier.yml").write_text('scopes:\n  type: str\n  default: ""\n', "utf-8")
    (template_dir / "{{ _copier_conf.answers_file }}.jinja").write_text(
        "{{ _copier_answers|to_nice_yaml -}}\n", "utf-8"
    )
    (template_dir / ".github").mkdir()
    (template_dir / ".github" / "labels.yml.jinja").write_text(
        "# template v1 header\n- name: type/bug\n- name: scope/{{ scopes }}\n", "utf-8"
    )

    def _git(cwd: Path, *args: str) -> str:
        res = run_subprocess(["git", "-C", str(cwd), *args], check=True)
        return res.stdout.strip()

    _git(template_dir, "init", "-b", "main")
    _git(template_dir, "config", "user.name", "Test")
    _git(template_dir, "config", "user.email", "test@example.com")
    _git(template_dir, "add", ".")
    _git(template_dir, "commit", "-m", "v1.0.0")
    _git(template_dir, "tag", "v1.0.0")

    (template_dir / ".github" / "labels.yml.jinja").write_text(
        "# template v2 header\n- name: type/bug\n- name: scope/{{ scopes }}\n", "utf-8"
    )
    _git(template_dir, "add", ".")
    _git(template_dir, "commit", "-m", "v2.0.0")
    _git(template_dir, "tag", "v2.0.0")

    dest_dir = tmp_path / "dest"
    dest_dir.mkdir()
    (dest_dir / ".github").mkdir()
    (dest_dir / ".github" / "labels.yml").write_text(
        "# repo own header\n- name: type/bug\n- name: scope/infra\n", "utf-8"
    )
    _git(dest_dir, "init", "-b", "main")
    _git(dest_dir, "config", "user.name", "Test")
    _git(dest_dir, "config", "user.email", "test@example.com")
    _git(dest_dir, "add", ".")
    _git(dest_dir, "commit", "-m", "init repo")

    rendered = tmp_path / "rendered"
    run_subprocess(
        [
            copier_bin,
            "copy",
            "--vcs-ref",
            "v1.0.0",
            "--defaults",
            "--quiet",
            "--data",
            "scopes=infra",
            str(template_dir),
            str(rendered),
        ],
        check=True,
    )
    (dest_dir / ".github" / "labels.yml").write_text(
        (rendered / ".github" / "labels.yml").read_text("utf-8"), "utf-8"
    )
    (dest_dir / ".copier-answers.yml").write_text(
        (rendered / ".copier-answers.yml").read_text("utf-8"), "utf-8"
    )
    _git(dest_dir, "add", ".")
    _git(dest_dir, "commit", "-m", "ci: add the files of the repository template")

    update = run_subprocess(
        [
            copier_bin,
            "update",
            "--skip-answered",
            "--defaults",
            "--vcs-ref",
            "v2.0.0",
            "--conflict",
            "inline",
        ],
        cwd=dest_dir,
        check=False,
    )
    assert update.returncode == 0, update.stderr
    porcelain = _git(dest_dir, "status", "--porcelain")
    unmerged_codes = {"UU", "AA", "DD", "AU", "UA", "DU", "UD"}
    assert not any(line[:2] in unmerged_codes for line in porcelain.splitlines())
    labels_text = (dest_dir / ".github" / "labels.yml").read_text("utf-8")
    assert not any(marker in labels_text for marker in ("<<<<<<<", "=======", ">>>>>>>"))
    assert "# template v2 header" in labels_text
    assert "scope/infra" in labels_text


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
