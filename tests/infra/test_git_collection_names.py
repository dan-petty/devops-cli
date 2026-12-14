"""Unit tests for `git_collection_names` in `devops_cli.infra.repo_content` (#9619)."""

from __future__ import annotations

from pathlib import Path

from devops_cli.infra.repo_content import git_collection_names


def test_git_collection_names_selects_typed_and_untyped_git_entries_only(tmp_path: Path) -> None:
    req = tmp_path / "requirements.yml"
    req.write_text(
        """
collections:
  - name: community.general
    type: galaxy
  - name: community.private
    type: git
    source: https://example.com/org/private.git
  - name: ./vendor/local.tar.gz
    type: file
  - type: git
    source: https://example.com/org/source-only.git
  - name: git+https://example.com/org/priv.git
  - git+https://example.com/org/priv.git,main
  - name: git@example.com:org/ssh-priv.git
  - source: git+https://example.com/org/ignored-source.git
  - name: git+https://example.com/org/galaxy-typed.git
    type: galaxy
  - 42
  - [nested, list]
""",
        encoding="utf-8",
    )

    assert git_collection_names(req) == (
        "community.private",
        "https://example.com/org/source-only.git",
        "git+https://example.com/org/priv.git",
        "git+https://example.com/org/priv.git,main",
        "git@example.com:org/ssh-priv.git",
    )


def test_git_collection_names_returns_empty_for_bare_list_invalid_yaml_or_missing_file(
    tmp_path: Path,
) -> None:
    bare_list = tmp_path / "bare.yml"
    bare_list.write_text("- name: community.private\n  type: git\n", encoding="utf-8")
    assert git_collection_names(bare_list) == ()

    bad_yaml = tmp_path / "bad.yml"
    bad_yaml.write_text("collections: [\n", encoding="utf-8")
    assert git_collection_names(bad_yaml) == ()

    assert git_collection_names(tmp_path / "missing.yml") == ()
