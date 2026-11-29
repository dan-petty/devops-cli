"""Tests for the hand-written code-span path validator (`devops docs check`, #4904)."""

from __future__ import annotations

from pathlib import Path

from devops_cli.docs.generator import DocGenerator
from devops_cli.docs.path_collector import check_documented_paths
from tests.support.fakes.process import ProcessAnswer, ProcessFake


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


def test_handwritten_skill_and_knowledge_base_stale_paths_fail_and_prompt_skips(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Hand-written docs, skills, and knowledge-base files are checked; prompt/record docs skip."""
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
        "docs/OK.md",
        ".agents/skills/demo/SKILL.md",
        "src/devops_cli/ai/knowledge_base/demo.md",
        "src/devops_cli/ai/tasks/prompt.md",
        "docs/HOMELAB_REPO_SWITCH.md",
    ]
    _seed_tracked(process_fake, tracked)

    findings = check_documented_paths(tmp_path)

    assert (
        len(findings),
        any(".agents/skills/demo/SKILL.md:1" in f and "docs/STALE_SKILL.md" in f for f in findings),
        any(
            "src/devops_cli/ai/knowledge_base/demo.md:2" in f and "docs/STALE_KB.md" in f
            for f in findings
        ),
        any("src/app.py" in f or "k8s/old.yaml" in f for f in findings),
    ) == (2, True, True, False)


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

    findings = check_documented_paths(tmp_path)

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


def test_globs_placeholders_filters_fences_and_single_git_call(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Globs, directory globs, (target), placeholders, non-paths, line suffixes, and 1 git call."""
    _write(tmp_path, "pyproject.toml", "[project]\nname = 'sample'\n")
    _write(
        tmp_path,
        "docs/ONE.md",
        "Valid dir glob `tests/gate/*_checks/`.\n"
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
        _write(tmp_path, f"docs/PAGE_{i}.md", f"Page {i} `tests/gate/*_checks/`.\n")

    tracked = [
        "pyproject.toml",
        "AGENTS.md",
        "docs/ONE.md",
        *[f"docs/PAGE_{i}.md" for i in range(10)],
        "tests/gate/tree_checks/a.py",
        "tests/support/fakes/clock.py",
        "src/devops_cli/docs/inventory.py",
        "src/devops_cli/roadmap/run.py",
        "src/devops_cli/valkey/cache.py",
        "src/devops_cli/gitea/client.py",
        "src/devops_cli/git/ops.py",
    ]
    _seed_tracked(process_fake, tracked)

    findings = check_documented_paths(tmp_path)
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
        any("README.md:1" in e and "docs/MISSING.md" in e for e in errors),
    ) == (
        False,
        1,
        True,
    )
