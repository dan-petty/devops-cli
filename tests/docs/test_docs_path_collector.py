"""Tests for the hand-written code-span path validator (`devops docs check`, #4904)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.docs.generator import DocGenerator
from devops_cli.docs.path_collector import (
    check_documented_env_vars,
    check_documented_flags,
    check_documented_paths,
    check_documented_settings,
    missing_paths_in_entries,
    missing_paths_in_text,
    tracked_tree_from_files,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.paths import REPO_ROOT

pytestmark = pytest.mark.live("git")


def _seed_tracked(process_fake: ProcessFake, tracked_paths: list[str]) -> None:
    """Answer `git ls-files -z` with NUL-delimited `tracked_paths`."""
    listing = "\0".join(tracked_paths) + "\0"
    process_fake.answer(
        lambda call: "git" in call.argv and "ls-files" in call.argv,
        ProcessAnswer(returncode=0, stdout=listing),
    )


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_handwritten_skill_knowledge_base_and_prompt_stale_paths_fail_and_record_skips(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Hand-written docs, skills, knowledge-base files and prompt documents are checked; record
    documents skip (#7652)."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(tmp_path, ".agents/skills/demo/SKILL.md", "Read `docs/STALE_SKILL.md`.\n")
    _write(
        tmp_path,
        "src/devops_cli/ai/knowledge_base/demo.md",
        "Line 1.\nSee `docs/STALE_KB.md`.\n",
    )
    _write(tmp_path, "src/devops_cli/ai/tasks/prompt.md", "Example `src/app.py:12`.\n")
    _write(tmp_path, "docs/HOMELAB_REPO_SWITCH.md", "Archived switch `k8s/old.yaml`.\n")
    tracked = [
        "pyproject.toml",
        "tests/support/present.py",
        "docs/OK.md",
        ".agents/skills/demo/SKILL.md",
        "src/devops_cli/ai/knowledge_base/demo.md",
        "src/devops_cli/ai/tasks/prompt.md",
        "docs/HOMELAB_REPO_SWITCH.md",
    ]
    _seed_tracked(process_fake, tracked)

    findings = [d.message for d in check_documented_paths(tmp_path)]

    assert (
        len(findings),
        any(".agents/skills/demo/SKILL.md:1" in f and "docs/STALE_SKILL.md" in f for f in findings),
        any(
            "src/devops_cli/ai/knowledge_base/demo.md:2" in f and "docs/STALE_KB.md" in f
            for f in findings
        ),
        any("src/app.py" in f or "k8s/old.yaml" in f for f in findings),
    ) == (3, True, True, True)


def test_top_level_and_package_paths_and_probable_replacements(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Missing top-level and matching-extension package paths report probable new paths (<=5)."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "README.md",
        "A `docs/OLD_GUIDE.md`.\n"
        "B `docs/guides/OLD_GUIDE.md`.\n"
        "C `roadmap/present.py`.\n"
        "D `roadmap/missing.py`.\n"
        "E `server/sched.go`.\n"
        "F `docs/SHARED.md`.\n",
    )
    _write(tmp_path, "docs/guides/OLD_GUIDE.md", "# Guide\n")
    candidates = [f"sub{i}/SHARED.md" for i in ["f", "e", "d", "c", "b", "a"]]
    tracked = [
        "pyproject.toml",
        "README.md",
        "docs/guides/OLD_GUIDE.md",
        "src/devops_cli/roadmap/present.py",
        "src/devops_cli/server/app.py",
        *candidates,
    ]
    _seed_tracked(process_fake, tracked)

    findings = [d.message for d in check_documented_paths(tmp_path)]

    old_guide = [f for f in findings if "docs/OLD_GUIDE.md" in f]
    missing_pkg = [f for f in findings if "roadmap/missing.py" in f]
    shared_msg = next(f for f in findings if "docs/SHARED.md" in f)
    assert (
        len(findings),
        len(old_guide),
        "docs/guides/OLD_GUIDE.md" in old_guide[0],
        len(missing_pkg),
        "subf/SHARED.md" not in shared_msg,
        all(f"sub{ch}/SHARED.md" in shared_msg for ch in ("a", "b", "c", "d", "e")),
    ) == (3, 1, True, 1, True, True)


def test_a_prompt_path_marked_as_an_example_is_skipped_and_an_unmarked_one_fails(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """An illustrative path in a prompt document carries the mark `*(example)*` or
    `_(example)_` after its code span, and the rule skips it. An unmarked stale path fails (#7652)."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "src/devops_cli/ai/tasks/prompt.md",
        "Example `src/app.py:12` *(example)*.\n"
        "Example `tests/roadmap/test_feature.py` _(example: the layout)_.\n"
        "Stale `tests/roadmap/test_gone.py`.\n",
    )
    _seed_tracked(
        process_fake,
        ["pyproject.toml", "tests/support/present.py", "src/devops_cli/ai/tasks/prompt.md"],
    )

    findings = [d.message for d in check_documented_paths(tmp_path)]

    assert findings == [
        "src/devops_cli/ai/tasks/prompt.md:3: code-span path 'tests/roadmap/test_gone.py' "
        "does not exist in git"
    ]


def test_globs_placeholders_filters_fences_and_single_git_call(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Globs, directory globs, (target), placeholders, non-paths, line suffixes, and 1 git call."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "docs/ONE.md",
        "Valid dir glob `tests/docs/*_cases/`.\n"
        "Bad file glob `src/devops_cli/docs/*.missing`.\n"
        "Target `docs/NEW_GUIDE.md` *(target)*.\n"
        "Target note `docs/FUTURE.md` _(target: later)_.\n"
        "Single ph ok `tests/support/fakes/<edge>.py`.\n"
        "Single ph bad `tests/nowhere/<edge>.py`.\n"
        "Two ph `roadmap/listing/<owner>/<name>.json`.\n"
        "Docker `valkey/valkey:9.1.2-alpine`.\n"
        "Obj `gitea/gitea-admin`.\n"
        "Bare `conftest.py`.\n"
        "Dot `./AGENTS.md` `../AGENTS.md` `.git/`.\n"
        "Line suffix `docs/GONE_LINE.md:12` and range `docs/GONE_RANGE.md:4-9`.\n"
        "```\n`docs/IN_FENCE.md`\n```\n",
    )
    for i in range(10):
        _write(tmp_path, f"docs/PAGE_{i}.md", f"Page {i} `tests/docs/*_cases/`.\n")

    tracked = [
        "pyproject.toml",
        "AGENTS.md",
        "docs/ONE.md",
        *[f"docs/PAGE_{i}.md" for i in range(10)],
        "tests/docs/one_cases/a.py",
        "tests/support/fakes/clock.py",
        "src/devops_cli/docs/inventory.py",
        "src/devops_cli/roadmap/run.py",
        "src/devops_cli/valkey/cache.py",
        "src/devops_cli/gitea/client.py",
        "src/devops_cli/git/ops.py",
    ]
    _seed_tracked(process_fake, tracked)

    findings = [d.message for d in check_documented_paths(tmp_path)]
    ls_calls = [c for c in process_fake.calls if "git" in c.argv and "ls-files" in c.argv]

    assert (
        len(ls_calls),
        len(findings),
        any("src/devops_cli/docs/*.missing" in f for f in findings),
        any("tests/nowhere/<edge>.py" in f for f in findings),
        any("docs/ONE.md:12" in f and "docs/GONE_LINE.md" in f for f in findings),
        any("docs/ONE.md:12" in f and "docs/GONE_RANGE.md" in f for f in findings),
    ) == (1, 4, True, True, True, True)


def test_doc_generator_check_docs_reports_code_span_path_findings(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`DocGenerator.check_docs` runs code-span path checks when `check_paths=True`."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(tmp_path, "README.md", "Broken `docs/MISSING.md`.\n")
    _seed_tracked(process_fake, ["pyproject.toml", "README.md", "docs/EXISTS.md"])

    ok, errors = DocGenerator(tmp_path).check_docs(
        tmp_path, docs={}, check_argv=False, check_paths=True
    )

    assert (
        ok,
        len(errors),
        any("README.md:1" in e.message and "docs/MISSING.md" in e.message for e in errors),
    ) == (
        False,
        1,
        True,
    )


def test_documented_env_vars_reports_unknown_and_skips_placeholders_and_shell_vars(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Unknown `DEVOPS_CLI_*` fails while known specs, `<placeholder>`, and `$VAR` pass (#4910)."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "docs/GUIDE.md",
        "Bad `DEVOPS_CLI_NOT_A_SETTING`.\n"
        "Good `DEVOPS_CLI_CONFIG` and `DEVOPS_CLI_AI_MODEL`.\n"
        "Placeholder `DEVOPS_CLI_<NAME>` and shell `$DEVOPS_CLI_HOME`.\n",
    )
    _seed_tracked(process_fake, ["pyproject.toml", "docs/GUIDE.md"])

    findings = check_documented_env_vars(tmp_path)
    ok, errors = DocGenerator(tmp_path).check_docs(
        tmp_path, docs={}, check_argv=False, check_paths=True
    )

    assert len(findings) == 1
    assert "docs/GUIDE.md:1" in findings[0].message
    assert "DEVOPS_CLI_NOT_A_SETTING" in findings[0].message
    assert ok is False
    assert any("DEVOPS_CLI_NOT_A_SETTING" in e.message for e in errors)


def test_documented_settings_reports_unknown_span_and_yaml_fence_and_skips_domains(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Unknown dotted settings fail in code spans and `config.yaml` fences (#4910)."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "docs/CONFIG.md",
        "Domain `example.com` and file `ci.yml`.\n"
        "Valid `ai.model`, `service.github_app.bot_login`, and `grafana.token`.\n"
        "```yaml\n"
        "# config.yaml\n"
        "ai:\n"
        "  not_a_setting: true\n"
        "  tasks:\n"
        "    review:\n"
        "      model: local\n"
        "```\n",
    )
    _seed_tracked(process_fake, ["pyproject.toml", "docs/CONFIG.md"])

    findings = check_documented_settings(tmp_path)

    assert len(findings) == 1
    assert "docs/CONFIG.md:" in findings[0].message
    assert "ai.not_a_setting" in findings[0].message


def test_documented_flags_reports_unknown_flag_on_table_row_and_skips_prose_flags(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Unknown flags on rows naming a `devops` command fail; prose `--help` alone skips (#4910)."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "docs/COMMANDS.md",
        "| Command | Option |\n"
        "| --- | --- |\n"
        "| `devops docs check` | `--output-dir` and `--not-a-flag` |\n"
        "General prose example `--help` without any command.\n",
    )
    _seed_tracked(process_fake, ["pyproject.toml", "docs/COMMANDS.md"])

    findings = check_documented_flags(tmp_path)

    assert len(findings) == 1
    assert "docs/COMMANDS.md:3" in findings[0].message
    assert "--not-a-flag" in findings[0].message


def test_repo_handwritten_docs_have_zero_env_setting_and_flag_findings() -> None:
    """The live repository has zero findings across env vars, settings, and flags (#4910)."""
    assert check_documented_env_vars(REPO_ROOT) == []
    assert check_documented_settings(REPO_ROOT) == []
    assert check_documented_flags(REPO_ROOT) == []


def test_shared_top_level_directory_resolves_package_paths_and_flags_missing(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Shared top-level directories fall through to `src/devops_cli/` subpackages (#7797)."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "docs/SELF_IMPROVEMENT.md",
        "Top `github/repository.yaml`.\n"
        "Pkg `github/merge_readiness.py`.\n"
        "Ph `github/merge_<part>.py`.\n"
        "Missing py `github/absent.py`.\n"
        "Missing yaml `github/absent.yaml`.\n",
    )
    _seed_tracked(
        process_fake,
        [
            "pyproject.toml",
            "docs/SELF_IMPROVEMENT.md",
            "github/repository.yaml",
            "src/devops_cli/github/merge_readiness.py",
        ],
    )

    findings = [d.message for d in check_documented_paths(tmp_path)]

    assert len(findings) == 2, findings
    assert any("github/absent.py" in f for f in findings), findings
    assert any("github/absent.yaml" in f for f in findings), findings
    assert not any("github/merge_readiness.py" in f for f in findings), findings
    assert not any("github/merge_<part>.py" in f for f in findings), findings


def test_doc_generator_check_docs_passes_with_shared_top_level_github_dir(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`DocGenerator.check_docs` accepts `github/merge_readiness.py` alongside `github/repository.yaml` (#7797)."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(tmp_path, "docs/SELF_IMPROVEMENT.md", "See `github/merge_readiness.py`.\n")
    _seed_tracked(
        process_fake,
        [
            "pyproject.toml",
            "docs/SELF_IMPROVEMENT.md",
            "github/repository.yaml",
            "src/devops_cli/github/merge_readiness.py",
        ],
    )

    ok, errors = DocGenerator(tmp_path).check_docs(
        tmp_path, docs={}, check_argv=False, check_paths=True
    )

    assert (ok, errors) == (True, [])


def test_missing_paths_skips_bracketed_url_rejected_by_urlsplit() -> None:
    """`missing_paths_in_text` and `missing_paths_in_entries` skip placeholder URLs like
    `https://[name]:6443/healthz` that `urllib.parse.urlsplit` rejects with `ValueError` (#9311)."""
    tree = tracked_tree_from_files(["src/devops_cli/docs/path_collector.py"])
    text = (
        "Check `https://[name]:6443/healthz`, plain https://[name]:6443/healthz, "
        "and `src/devops_cli/docs/missing.py`."
    )

    assert missing_paths_in_text(tree, text) == ["src/devops_cli/docs/missing.py"]
    assert missing_paths_in_entries(
        tree, ["https://[name]:6443/healthz", "src/devops_cli/docs/missing.py"]
    ) == ["src/devops_cli/docs/missing.py"]
