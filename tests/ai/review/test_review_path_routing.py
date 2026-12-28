"""Planning documents, generated references and lockfiles stay off persona pages (#948).

In two past branch reviews those paths took 58 of 214 persona pages (27%) and 77 of
319 (24%), and a hand triage of 23 reported findings on them found none valid. Path reviews, branch
reviews and pull request reviews decide it with one predicate. A routed file still reaches the
secret scan, and a change that routes every file makes no model call.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from devops_cli.ai.review.flags import ReviewStageFlags
from devops_cli.ai.review.pipeline import ReviewPipelineOrchestrator
from devops_cli.ai.review.protocol import ReviewLLMClient
from devops_cli.ai.review.runner import (
    ReviewClients,
    _collect_file_blocks,
    _prepare_pr_content,
    _prepare_watch_content,
    execute_review_workflow,
    prepare_branch_content,
)
from devops_cli.ai.review_schema import Finding
from devops_cli.commands.review import (
    _resolve_multi_target_details,
    _resolve_single_target_details,
)
from devops_cli.commands.review import app as review_app
from devops_cli.review.diff import diff_blocks, diff_file_names
from devops_cli.security.base import ScanOutcome
from tests.support.fakes.github import (
    pull_request_file_payload,
    pull_request_payload,
    route_file,
    route_pull_request,
    route_pull_request_changes,
)
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.fakes.scanners import ScannerFake

if TYPE_CHECKING:
    from tests.support.fakes.git import GitFake
    from tests.support.fakes.github import GitHubApiFake

_ROUTED = (
    "openspec/changes/1-x/tasks.md",
    "docs/commands/ai.md",
    "docs/CLI_REFERENCE.md",
)
_TEXT = {
    "src/app.py": "def run() -> int:\n    return 1\n",
    **{rel: f"# {rel}\n\nPlanning notes.\n" for rel in _ROUTED},
}


def _diff(paths: tuple[str, ...]) -> str:
    """A unified diff adding each path with its text."""
    return "".join(
        f"diff --git a/{rel} b/{rel}\nnew file mode 100644\n--- /dev/null\n+++ b/{rel}\n"
        f"@@ -0,0 +1,{_TEXT[rel].count(chr(10))} @@\n"
        + "".join(f"+{line}\n" for line in _TEXT[rel].splitlines())
        for rel in paths
    )


def _page_files(pages: list[str]) -> list[str]:
    return sorted({name for page in pages for name in diff_file_names(page)})


def _write(root: Path, paths: tuple[str, ...]) -> None:
    for rel in paths:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(_TEXT[rel], encoding="utf-8")


class _RoutingGit:
    def __init__(self, root: Path, git_fake: GitFake) -> None:
        self.root = root.resolve()
        self.git_fake = git_fake
        self.branches: dict[str, str] = {"main": "1" * 40}
        self.current_branch: str = "main"
        self.changed_files: tuple[str, ...] = ()
        self.commits: dict[str, set[str]] = {}
        (self.root / ".git").mkdir(parents=True, exist_ok=True)

    def run_cmd(self, *args: str) -> None:
        cmd = list(args)
        if not cmd:
            return
        if cmd[0] == "init":
            branch = cmd[cmd.index("-b") + 1] if "-b" in cmd else "main"
            self.current_branch = branch
            self.branches[branch] = "1" * 40
        elif cmd[0] in ("switch", "checkout"):
            branch = cmd[-1]
            self.current_branch = branch
            self.branches[branch] = "2" * 40
        elif cmd[0] == "commit":
            sha = self.branches.get(self.current_branch, "1" * 40)
            files = {
                p.relative_to(self.root).as_posix()
                for p in self.root.rglob("*")
                if p.is_file() and not p.is_relative_to(self.root / ".git")
            }
            self.commits[sha] = files
            self.changed_files = tuple(f for f in sorted(files) if f != "README.md")

    def _handle_rev_parse(self, argv: tuple[str, ...]) -> ProcessAnswer:
        if "--abbrev-ref" in argv:
            return ProcessAnswer(stdout=self.current_branch + "\n")
        if "--show-toplevel" in argv:
            return ProcessAnswer(stdout=str(self.root) + "\n")
        if "--verify" in argv:
            ref = argv[-1].replace("refs/heads/", "")
            if ref in self.branches:
                return ProcessAnswer(stdout=self.branches[ref] + "\n")
            return ProcessAnswer(returncode=1)
        return ProcessAnswer(stdout="2" * 40 + "\n")

    def _handle_diff(self, argv: tuple[str, ...]) -> ProcessAnswer:
        if "-z" in argv:
            status_z = "".join(f"A\0{rel}\0" for rel in self.changed_files)
            return ProcessAnswer(stdout=status_z)
        if "HEAD" in argv:
            return ProcessAnswer(stdout="")
        return ProcessAnswer(stdout=_diff(self.changed_files))

    def _handle_ls_files(self, argv: tuple[str, ...]) -> ProcessAnswer:
        files = [
            p.relative_to(self.root).as_posix()
            for p in sorted(self.root.rglob("*"))
            if p.is_file() and not p.is_relative_to(self.root / ".git")
        ]
        delim = "\0" if "-z" in argv else "\n"
        return ProcessAnswer(stdout=delim.join(files) + delim)

    def _handle_ls_tree(self, argv: tuple[str, ...]) -> ProcessAnswer:
        rev = argv[argv.index("--") - 1]
        rel_path = argv[-1]
        sha = self.branches.get(rev, rev)
        snapshot = self.commits.get(sha, set())
        if rel_path in snapshot:
            return ProcessAnswer(stdout=f"100644 blob abcdef\t{rel_path}\0")
        return ProcessAnswer(stdout="")

    def _handle_cat_file(self, argv: tuple[str, ...]) -> ProcessAnswer:
        rel = (
            argv[-1]
            if not argv[-1].startswith("-")
            else self.changed_files[0]
            if self.changed_files
            else ""
        )
        return ProcessAnswer(stdout=_TEXT.get(rel, ""))

    def _handle_misc(self, argv: tuple[str, ...]) -> ProcessAnswer | None:
        if "check-ignore" in argv:
            return ProcessAnswer(returncode=1)
        if "status" in argv:
            return ProcessAnswer(stdout="")
        if "log" in argv:
            return ProcessAnswer(stdout="2026-01-01T00:00:00+00:00\n")
        if "for-each-ref" in argv:
            return ProcessAnswer(stdout="\n".join(self.branches.keys()) + "\n")
        if "merge-base" in argv:
            return ProcessAnswer(stdout="1" * 40 + "\n")
        return None

    def handle_call(self, call: ProcessCall) -> ProcessAnswer:
        argv = call.argv
        if misc := self._handle_misc(argv):
            return misc
        if "rev-parse" in argv:
            return self._handle_rev_parse(argv)
        if "diff" in argv:
            return self._handle_diff(argv)
        if "ls-files" in argv:
            return self._handle_ls_files(argv)
        if "ls-tree" in argv:
            return self._handle_ls_tree(argv)
        if "cat-file" in argv:
            return self._handle_cat_file(argv)
        return ProcessAnswer()


def _git_directory(call: ProcessCall) -> Path | None:
    """The directory a git call reads, from its `-C` argument, else from its working directory."""
    argv = call.argv
    if "-C" in argv:
        return Path(argv[argv.index("-C") + 1]).resolve()
    return call.cwd.resolve() if call.cwd is not None else None


@pytest.fixture
def git(git_fake: GitFake) -> Callable[..., None]:
    state_by_root: dict[Path, _RoutingGit] = {}

    def _answers(call: ProcessCall, root: Path) -> bool:
        directory = _git_directory(call)
        return directory is not None and directory.is_relative_to(root)

    def _get_state(root: Path) -> _RoutingGit:
        resolved = root.resolve()
        if resolved not in state_by_root:
            state = _RoutingGit(root, git_fake)
            state_by_root[resolved] = state
            git_fake.answer(lambda call, _root=resolved: _answers(call, _root), state.handle_call)
        return state_by_root[resolved]

    def run(repo: Path, *args: str) -> None:
        state = _get_state(repo)
        state.run_cmd(*args)

    return run


def _project(tmp_path: Path, git: Callable[..., None]) -> Path:
    """A repository holding the code and every routed file, uncommitted.

    It is a directory of its own: the test's own configuration sits in `tmp_path`.
    """
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    _write(root, tuple(_TEXT))
    return root


def _branch(root: Path, git: Callable[..., None], changed: tuple[str, ...]) -> None:
    """A repository whose `feature` branch adds `changed` to `main`."""
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("# Project\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    git(root, "switch", "-qc", "feature")
    _write(root, changed)
    git(root, "add", ".")
    git(root, "commit", "-qm", "change")


def test_the_branch_page_builder_keeps_only_reviewable_files() -> None:
    """Verify a diff touching code, a change folder and generated command references gives persona
    pages for the code alone."""
    assert _page_files(diff_blocks(_diff(("src/app.py", *_ROUTED)))) == ["src/app.py"]


def test_a_branch_review_reaches_the_personas_with_only_reviewable_files(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """Verify `devops review branch` pages hold only `src/app.py`."""
    root = tmp_path / "project"
    _branch(root, git, ("src/app.py", *_ROUTED))

    pages, *_ = prepare_branch_content("feature", "main", root, working_directory=root)

    assert _page_files(pages) == ["src/app.py"]


def test_a_pr_review_reaches_the_personas_with_only_reviewable_files(
    tmp_path: Path, github_api: GitHubApiFake
) -> None:
    """Verify `devops review pr` pages hold only `src/app.py`, offline against the GitHub API fake."""
    pull = pull_request_payload(
        title="Add the app and its paperwork",
        head_sha="head",
        head_repo="o/r",
        base_sha="base",
        base_repo="o/r",
    )
    route_pull_request(github_api, "o/r", 1, pull)
    route_pull_request_changes(
        github_api,
        pull,
        *[pull_request_file_payload(rel, "added") for rel in _TEXT],
        merge_base="base",
        diff=_diff(tuple(_TEXT)),
    )
    for rel, text in _TEXT.items():
        route_file(github_api, "o/r", rel, "head", text)

    pages, *_ = _prepare_pr_content(1, "o/r", head_dir=tmp_path)

    assert _page_files(pages) == ["src/app.py"]


def test_a_path_review_skips_planning_and_generated_documents(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """Verify a path review reads the code and leaves the routed files and lockfiles out."""
    root = _project(tmp_path, git)
    (root / "uv.lock").write_text("version = 1\n", encoding="utf-8")

    assert _page_files(_collect_file_blocks(root, "*")) == ["src/app.py"]


def test_a_path_review_hands_its_routed_files_to_the_secret_scan(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """Verify `devops review path` gives the review workflow the files it routed, for the
    secret scan."""
    root = _project(tmp_path, git)
    with (
        patch("devops_cli.commands.review._make_review_clients"),
        patch("devops_cli.commands.review._init_logfire_if_enabled"),
        patch("devops_cli.commands.review.execute_review_workflow", return_value=[]) as workflow,
    ):
        result = CliRunner().invoke(review_app, ["path", str(root)])

    assert (result.exit_code, sorted(workflow.call_args.kwargs["routed_files"])) == (
        0,
        sorted(_ROUTED),
    )


@pytest.fixture
def secret_scan(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[list[Path]]]:
    """Fake Gitleaks and Semgrep, recording the paths each reads; Gitleaks finds a secret in
    the change folder."""
    seen: dict[str, list[list[Path]]] = {"Gitleaks": [], "Semgrep": []}

    def gitleaks(paths: list[Path], **_: Any) -> ScanOutcome:
        seen["Gitleaks"].append(list(paths))
        hits = [p for p in paths if p.parent.name == "1-x"]
        return ScanOutcome(
            "ran",
            [
                Finding(
                    title="[GITLEAKS:generic-api-key] Secret in a change folder",
                    location=f"{hit}:3",
                    severity="HIGH",
                )
                for hit in hits
            ],
        )

    def semgrep(paths: list[Path], **_: Any) -> ScanOutcome:
        seen["Semgrep"].append(list(paths))
        return ScanOutcome("ran", [])

    monkeypatch.setattr("devops_cli.security.gitleaks.run_gitleaks_scan", gitleaks)
    monkeypatch.setattr("devops_cli.security.semgrep.run_semgrep_scan", semgrep)
    monkeypatch.setattr(
        "devops_cli.security.bandit.run_bandit_scan", lambda *_, **__: ScanOutcome("ran")
    )
    return seen


def test_a_routed_file_still_reaches_the_secret_scan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    secret_scan: dict[str, list[list[Path]]],
    scanner_fake: ScannerFake,
) -> None:
    """Verify Gitleaks reads a changed plan the personas never see, Semgrep does not, and
    the secret it finds lands in a payload of its own that persona review skips."""
    monkeypatch.chdir(tmp_path)
    _write(tmp_path, ("src/app.py", "openspec/changes/1-x/tasks.md"))
    client = MagicMock()
    client._config = None
    orchestrator = ReviewPipelineOrchestrator(
        session_id="s948-routed",
        target_dir=tmp_path,
        llm_client=client,
        secret_scan_files=["openspec/changes/1-x/tasks.md"],
        tool_executor=scanner_fake,
    )

    payloads = orchestrator.init_per_file_payloads(["src/app.py"], {})

    assert (
        secret_scan["Gitleaks"],
        secret_scan["Semgrep"],
        {p.file_path: [f.title for f in p.findings] for p in payloads},
    ) == (
        [[tmp_path / "src/app.py", tmp_path / "openspec/changes/1-x/tasks.md"]],
        [[tmp_path / "src/app.py"]],
        {
            "src/app.py": [],
            "openspec/changes/1-x/tasks.md": [
                "[GITLEAKS:generic-api-key] Secret in a change folder"
            ],
        },
    )


def test_a_branch_with_only_routed_files_makes_no_model_call(
    tmp_path: Path,
    git: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
    secret_scan: dict[str, list[list[Path]]],
) -> None:
    """Verify a branch that touches only a change folder calls no model, still scans the change
    folder for secrets, and says that only the secret scan reads it. The page builder yielded one
    empty page, the orchestrator found no files, and the legacy engine sent that page to the
    model."""
    root = tmp_path / "project"
    _branch(root, git, ("openspec/changes/1-x/tasks.md",))
    pages, title, target, base_revision = prepare_branch_content(
        "feature", "main", root, working_directory=root
    )
    model = MagicMock(spec=ReviewLLMClient)
    printed: list[str] = []
    monkeypatch.setattr(
        "devops_cli.ai.review.runner.print_info", lambda text, **_: printed.append(text)
    )

    execute_review_workflow(
        pages,
        title,
        False,
        ReviewClients(analysis=model),
        target_type="branch",
        target_ref=target,
        target_dir=root,
        stage_flags=ReviewStageFlags(group_analysis=False),
        base_revision=base_revision,
    )

    assert (
        model.method_calls,
        secret_scan["Gitleaks"],
        any("which only the secret scan reads" in line for line in printed),
    ) == ([], [[root / "openspec/changes/1-x/tasks.md"]], True)


def _review_routed_branch(
    tmp_path: Path,
    git: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
    stage_flags: ReviewStageFlags | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Review a branch touching only a change folder; what was printed, and findings.json."""
    root = tmp_path / "project"
    _branch(root, git, ("openspec/changes/1-x/tasks.md",))
    pages, title, target, base_revision = prepare_branch_content(
        "feature", "main", root, working_directory=root
    )
    printed: list[str] = []
    monkeypatch.setattr(
        "devops_cli.ai.review.runner.print_info", lambda text, **_: printed.append(text)
    )
    model = MagicMock(spec=ReviewLLMClient)
    execute_review_workflow(
        pages,
        title,
        False,
        ReviewClients(analysis=model),
        target_type="branch",
        target_ref=target,
        target_dir=root,
        stage_flags=stage_flags,
        base_revision=base_revision,
    )
    [written] = (tmp_path / ".data" / "reviews").glob("*/findings.json")
    return printed, json.loads(written.read_text(encoding="utf-8"))


def test_a_secret_in_a_routed_file_keeps_its_severity(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a secret Gitleaks finds in a change folder is reported at the severity
    Gitleaks gave it. A document cap once made it LOW, hidden from the terminal, while the same
    secret in `src/` stayed HIGH."""

    def gitleaks(paths: list[Path], **_: Any) -> ScanOutcome:
        return ScanOutcome(
            "ran",
            [
                Finding(
                    title="[GITLEAKS] Secret detected: OpenAI API Key",
                    location=f"{path}:3",
                    severity="CRITICAL",
                )
                for path in paths
            ],
        )

    monkeypatch.setattr("devops_cli.security.gitleaks.run_gitleaks_scan", gitleaks)

    _, written = _review_routed_branch(tmp_path, git, monkeypatch)

    assert [
        (f["title"], f["severity"], f["severity_raw"], f["status"]) for f in written["findings"]
    ] == [("[GITLEAKS] Secret detected: OpenAI API Key", "CRITICAL", None, "UNVERIFIED")]


@pytest.mark.usefixtures("secret_scan")
def test_a_review_of_routed_files_records_no_persona(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify findings.json names no persona when none ran; it named devsecops, architect and
    qa."""
    _, written = _review_routed_branch(tmp_path, git, monkeypatch)

    assert "personas" not in written


def test_a_review_of_routed_files_without_the_static_scan_says_nothing_was_scanned(
    tmp_path: Path,
    git: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
    secret_scan: dict[str, list[list[Path]]],
) -> None:
    """Verify `--no-static-scan` on a review of routed files says the static scan was off, and
    Gitleaks reads nothing; it said the secret scan still read them."""
    printed, _ = _review_routed_branch(
        tmp_path, git, monkeypatch, stage_flags=ReviewStageFlags(static_scan=False)
    )

    assert (
        secret_scan["Gitleaks"],
        any("secret scan still reads" in line for line in printed),
        any("The static scan is off, so none of the 1 is read." in line for line in printed),
    ) == ([], False, True)


# A path review of more than one target names and resolves the file of each target (#12007).

_ONE_SAME = "def run() -> int:\n    return 1\n"
_TWO_SAME = "def run() -> str:\n    return 'two'\n"
_TWO_ONLY = "def only() -> int:\n    return 2\n"
_PLANNING = "openspec/changes/1-x/tasks.md"


def _two_repositories(
    tmp_path: Path, git: Callable[..., None], *, planning_document: bool = False
) -> tuple[Path, Path, Path]:
    """Two git repositories `one` and `two` in a folder that is no repository, each with
    `same.py`, and `only.py` in `two` alone."""
    folder = tmp_path / "targets"
    folder.mkdir()
    one, two = folder / "one", folder / "two"
    for root in (one, two):
        root.mkdir()
        git(root, "init", "-q")
    (one / "same.py").write_text(_ONE_SAME, encoding="utf-8")
    (two / "same.py").write_text(_TWO_SAME, encoding="utf-8")
    (two / "only.py").write_text(_TWO_ONLY, encoding="utf-8")
    if planning_document:
        (two / _PLANNING).parent.mkdir(parents=True)
        (two / _PLANNING).write_text("# Tasks\n", encoding="utf-8")
    return folder, one, two


def _orchestrator(
    target_dir: Path, label_root: Path | None, label_targets: tuple[Path, ...] = ()
) -> ReviewPipelineOrchestrator:
    """The review pipeline of a path review, with the label root and targets of its plan."""
    client = MagicMock()
    client._config = None
    return ReviewPipelineOrchestrator(
        session_id="s12007",
        target_dir=target_dir,
        llm_client=client,
        label_root=label_root,
        label_targets=label_targets,
    )


def _resolved_pages(
    pages: list[str],
    target_dir: Path,
    label_root: Path | None,
    label_targets: tuple[Path, ...] = (),
) -> dict[str, Path]:
    """The path that the review pipeline resolves each page's label to."""
    orchestrator = _orchestrator(target_dir, label_root, label_targets)
    return {
        label: orchestrator._resolve_file_path(label)
        for page in pages
        for label in diff_file_names(page)
    }


def _page_text(pages: list[str], label: str) -> str:
    """The body of the page that names `label`."""
    [page] = [p for p in pages if diff_file_names(p) == [label]]
    return page


def test_a_multi_target_review_labels_each_target_s_file(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify `devops review path one two` names `one/same.py` and `two/same.py` apart, and
    resolves each page to the file whose text the page holds."""
    monkeypatch.chdir(tmp_path)
    folder, one, two = _two_repositories(tmp_path, git)

    plan = _resolve_multi_target_details([Path("one"), Path("two")], "*.py", folder, None)

    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)
    assert sorted(resolved) == ["one/same.py", "two/only.py", "two/same.py"]
    assert resolved == {
        "one/same.py": one / "same.py",
        "two/only.py": two / "only.py",
        "two/same.py": two / "same.py",
    }
    assert all(path.exists() for path in resolved.values())
    for label, path in resolved.items():
        marker = path.read_text(encoding="utf-8").splitlines()[-1]
        assert marker in _page_text(plan.pages, label)


def test_a_file_that_only_the_second_target_holds_resolves(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify the page of `only.py`, which `two` alone holds, resolves to `two/only.py`, not to
    the missing `one/only.py`."""
    monkeypatch.chdir(tmp_path)
    folder, one, two = _two_repositories(tmp_path, git)

    plan = _resolve_multi_target_details([Path("one"), Path("two")], "*.py", folder, None)
    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)

    assert (resolved["two/only.py"], resolved["two/only.py"].exists()) == (
        two / "only.py",
        True,
    )
    assert not (one / "only.py").exists()


def test_a_planning_document_of_a_later_target_stays_off_the_pages(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a change folder of the second target stays off the pages, keeps its multi-target
    label in the secret-scan files, and that this label resolves to the file."""
    monkeypatch.chdir(tmp_path)
    folder, _, two = _two_repositories(tmp_path, git, planning_document=True)

    plan = _resolve_multi_target_details([Path("one"), Path("two")], "*", folder, None)

    assert plan.routed_files == [f"two/{_PLANNING}"]
    assert not any(_PLANNING in label for label in _page_files(plan.pages))
    orchestrator = _orchestrator(plan.target_dir, plan.label_root, plan.label_targets)
    assert orchestrator._resolve_file_path(plan.routed_files[0]) == two / _PLANNING


def test_a_single_target_keeps_its_label_and_resolution(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a path review of one folder keeps the repository-relative label and resolves it
    inside that folder."""
    monkeypatch.chdir(tmp_path)
    folder, one, _ = _two_repositories(tmp_path, git)

    plan = _resolve_single_target_details(Path("one"), "*.py", folder, None)

    assert (plan.label_root, _page_files(plan.pages), plan.target_dir) == (
        None,
        ["same.py"],
        one,
    )
    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)
    assert resolved == {"same.py": one / "same.py"}


def test_two_folders_of_one_repository_keep_their_repository_labels(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify two folders of one repository set no label root: their labels stay relative to
    the repository, and each label resolves to its own file."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    for folder in ("pkg/one", "pkg/two"):
        (root / folder).mkdir(parents=True)
        (root / folder / "same.py").write_text(_ONE_SAME, encoding="utf-8")

    plan = _resolve_multi_target_details([Path("pkg/one"), Path("pkg/two")], "*.py", root, None)

    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)
    assert plan.label_root is None
    assert resolved == {
        "pkg/one/same.py": root / "pkg/one/same.py",
        "pkg/two/same.py": root / "pkg/two/same.py",
    }


def test_a_label_outside_the_targets_does_not_resolve_to_a_file_there(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a label below a label root that holds every target, but outside every target,
    resolves to no existing file, even when that file exists below the label root."""
    monkeypatch.chdir(tmp_path)
    first, second = tmp_path / "trees" / "one", tmp_path / "other" / "two"
    for root in (first, second):
        root.mkdir(parents=True)
        git(root, "init", "-q")
        (root / "same.py").write_text(_ONE_SAME, encoding="utf-8")
    outside = tmp_path / "outside.py"
    outside.write_text(_TWO_SAME, encoding="utf-8")

    plan = _resolve_multi_target_details(
        [Path("trees/one"), Path("other/two")], "*.py", tmp_path, None
    )
    orchestrator = _orchestrator(plan.target_dir, plan.label_root, plan.label_targets)

    resolved = orchestrator._resolve_file_path("outside.py")

    assert plan.label_root == tmp_path.resolve()
    assert resolved != outside.resolve()
    assert not resolved.exists()
    assert resolved.is_relative_to(plan.label_root)


def test_a_missing_file_of_a_later_target_keeps_its_own_target_path(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a label of the second target whose file does not exist resolves inside that
    target, not to a file of the same name in the first target."""
    monkeypatch.chdir(tmp_path)
    folder, one, two = _two_repositories(tmp_path, git)
    (one / "gone.py").write_text(_ONE_SAME, encoding="utf-8")

    plan = _resolve_multi_target_details([Path("one"), Path("two")], "*.py", folder, None)
    orchestrator = _orchestrator(plan.target_dir, plan.label_root, plan.label_targets)

    resolved = orchestrator._resolve_file_path("two/gone.py")

    assert resolved == (two / "gone.py").resolve()
    assert not resolved.exists()
    assert resolved != (one / "gone.py").resolve()


def test_a_symlink_that_leaves_the_targets_does_not_resolve_to_a_file(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a label whose symlink leaves the targets resolves to no existing file, even when
    the first target holds a file of the same name."""
    monkeypatch.chdir(tmp_path)
    folder, one, two = _two_repositories(tmp_path, git)
    outside = tmp_path / "outside.py"
    outside.write_text(_TWO_SAME, encoding="utf-8")
    (two / "link.py").symlink_to(outside)
    (one / "link.py").write_text(_ONE_SAME, encoding="utf-8")

    plan = _resolve_multi_target_details([Path("one"), Path("two")], "*.py", folder, None)
    orchestrator = _orchestrator(plan.target_dir, plan.label_root, plan.label_targets)

    resolved = orchestrator._resolve_file_path("two/link.py")

    assert not resolved.exists()
    assert resolved not in {outside.resolve(), (one / "link.py").resolve()}


def test_a_symlink_between_two_targets_resolves_to_the_file_whose_text_its_page_holds(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page builder reads through a symlink, so the page of `two/link.py` holds the text of
    `one/real.py`, and its label resolves to that file."""
    monkeypatch.chdir(tmp_path)
    folder, one, two = _two_repositories(tmp_path, git)
    (one / "real.py").write_text("ONE_REAL = 1\n", encoding="utf-8")
    (two / "link.py").symlink_to(one / "real.py")

    plan = _resolve_multi_target_details([Path("one"), Path("two")], "*.py", folder, None)
    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)

    (page,) = [page for page in plan.pages if "two/link.py" in page]
    assert "ONE_REAL = 1" in page
    assert resolved["two/link.py"] == (one / "real.py").resolve()


def test_a_label_outside_the_targets_resolves_to_no_file_when_the_fallback_exists(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file below the label root that has the name of the fallback path is not read either."""
    monkeypatch.chdir(tmp_path)
    folder, _one, _two = _two_repositories(tmp_path, git)
    taken = folder / ".unresolved" / "outside.py"
    taken.parent.mkdir()
    taken.write_text(_TWO_SAME, encoding="utf-8")

    plan = _resolve_multi_target_details([Path("one"), Path("two")], "*.py", folder, None)
    orchestrator = _orchestrator(plan.target_dir, plan.label_root, plan.label_targets)

    assert not orchestrator._resolve_file_path("outside.py").exists()


def test_a_watch_review_labels_a_changed_file_of_the_second_target(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A watch review of two repositories labels a changed file of the second target from the
    multi-target label root, and resolves it to the file whose text the page holds."""
    monkeypatch.chdir(tmp_path)
    folder, one, two = _two_repositories(tmp_path, git)
    pages = _prepare_watch_content(
        [two / "same.py"],
        [one, two],
        "*.py",
        working_directory=folder,
        label_root=folder.resolve(),
    )

    plan = _resolve_multi_target_details([one, two], "*.py", folder, pages)
    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)

    assert (plan.label_root, plan.label_targets) == (
        folder.resolve(),
        (one.resolve(), two.resolve()),
    )
    assert resolved == {"two/same.py": (two / "same.py").resolve()}
    assert _TWO_SAME.splitlines()[-1] in _page_text(plan.pages, "two/same.py")


def test_a_watch_review_labels_a_changed_file_of_the_first_target(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A watch review of two repositories labels a changed file of the first target from the
    multi-target label root, and resolves it to its own file."""
    monkeypatch.chdir(tmp_path)
    folder, one, two = _two_repositories(tmp_path, git)
    pages = _prepare_watch_content(
        [one / "same.py"],
        [one, two],
        "*.py",
        working_directory=folder,
        label_root=folder.resolve(),
    )

    plan = _resolve_multi_target_details([one, two], "*.py", folder, pages)
    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)

    assert resolved == {"one/same.py": (one / "same.py").resolve()}
    assert _ONE_SAME.splitlines()[-1] in _page_text(plan.pages, "one/same.py")


def test_a_watch_review_of_one_target_keeps_its_label(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A watch review of one target sets no label root and keeps the repository-relative
    label."""
    monkeypatch.chdir(tmp_path)
    folder, one, _two = _two_repositories(tmp_path, git)
    pages = _prepare_watch_content([one / "same.py"], [one], "*.py", working_directory=folder)

    plan = _resolve_single_target_details(Path("one"), "*.py", folder, pages)
    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)

    assert (plan.label_root, _page_files(pages)) == (None, ["same.py"])
    assert resolved == {"same.py": (one / "same.py").resolve()}


def test_a_watch_review_of_two_folders_of_one_repository_keeps_its_labels(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A watch review of two folders of one repository sets no label root, keeps the labels
    relative to the repository, and resolves each label to its own file."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    for folder in ("pkg/one", "pkg/two"):
        (root / folder).mkdir(parents=True)
        (root / folder / "same.py").write_text(_ONE_SAME, encoding="utf-8")
    pages = _prepare_watch_content(
        [root / "pkg/one/same.py", root / "pkg/two/same.py"],
        [Path("pkg/one"), Path("pkg/two")],
        "*.py",
        working_directory=root,
    )

    plan = _resolve_multi_target_details([Path("pkg/one"), Path("pkg/two")], "*.py", root, pages)
    resolved = _resolved_pages(plan.pages, plan.target_dir, plan.label_root, plan.label_targets)

    assert (plan.label_root, _page_files(pages)) == (
        None,
        ["pkg/one/same.py", "pkg/two/same.py"],
    )
    assert resolved == {
        "pkg/one/same.py": (root / "pkg/one/same.py").resolve(),
        "pkg/two/same.py": (root / "pkg/two/same.py").resolve(),
    }


def test_the_watch_path_passes_the_multi_target_label_root(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify `devops review path one two --watch` gives the review workflow the page labelled
    from the multi-target label root, and that root and its targets."""
    folder, one, two = _two_repositories(tmp_path, git)
    monkeypatch.chdir(folder)
    from devops_cli.watchers.file_watcher import DebouncedFileWatcher

    def fake_watch(self: DebouncedFileWatcher) -> None:
        self.on_change([two / "same.py"])

    with (
        patch("devops_cli.commands.review._make_review_clients"),
        patch("devops_cli.commands.review._init_logfire_if_enabled"),
        patch("devops_cli.commands.review.execute_review_workflow", return_value=[]) as workflow,
        patch.object(DebouncedFileWatcher, "watch", fake_watch),
    ):
        result = CliRunner().invoke(review_app, ["path", "one", "two", "--watch"])

    assert result.exit_code == 0
    pages = workflow.call_args.args[0]
    assert _page_files(pages) == ["two/same.py"]
    assert workflow.call_args.kwargs["label_root"] == folder.resolve()
    assert workflow.call_args.kwargs["label_targets"] == (one.resolve(), two.resolve())
