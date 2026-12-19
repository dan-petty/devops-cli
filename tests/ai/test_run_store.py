"""The evaluation run store: every benchmark and evaluation kept locally (#554, #8999)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.ai import run_store
from devops_cli.ai.run_store import (
    Mechanism,
    digest,
    get_run,
    load_runs,
    new_run,
    record_run,
    save_run,
)
from devops_cli.commands.k8s.stack_lifecycle import MANIFESTS_BY_STACK
from devops_cli.config.settings import (
    AITaskOverride,
    load_settings,
)
from devops_cli.main import app
from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessAnswer

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

cli = CliRunner(env={"COLUMNS": "250", "NO_COLOR": "1", "TERM": "dumb"})


def test_digest_pinned_to_literal_values() -> None:
    """Fixed inputs map to literal 16-hex sha256 digests."""
    d1 = {"a": 1, "b": "hello"}
    d2 = {
        "model": "qwen2.5-coder:7b",
        "nested": {"count": 42, "items": [1, 2, 3]},
        "temperature": 0.2,
    }
    assert (digest(d1), digest(d2)) == ("d84ab9f857534737", "d9c365f360f72c16")


def test_digest_fails_when_json_options_differ() -> None:
    """Changing json.dumps options (such as separators or sort_keys) changes the digest."""
    d1 = {"a": 1, "b": "hello"}
    default_sep = json.dumps(d1, sort_keys=True)
    assert hashlib.sha256(default_sep.encode()).hexdigest()[:16] != digest(d1)


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_a_record_names_its_setup_and_subject_by_content() -> None:
    """Verify equal setups and subjects share a digest whatever their key order, and the record
    carries the devops-cli version and the checkout's commit."""
    from devops_cli import __version__

    a = new_run(Mechanism.PROMPT_EVAL, setup={"a": 1, "b": [2]}, subject={"x": 1}, results={})
    b = new_run(Mechanism.PROMPT_EVAL, setup={"b": [2], "a": 1}, subject={"x": 2}, results={})
    in_source_tree = "src/devops_cli/" in Path(run_store.__file__).resolve().as_posix()
    commit_matches = (
        (a.commit or "").split("-")[0].isalnum() if in_source_tree else a.commit is None
    )

    assert (
        a.fingerprint == b.fingerprint,
        a.subject_key == b.subject_key,
        a.run_id == b.run_id,
        a.version,
        commit_matches,
    ) == (True, False, False, __version__, True)


def test_records_are_kept_by_mechanism_and_read_back_oldest_first(tmp_path: Path) -> None:
    """Verify records round-trip through the data directory, by mechanism, skipping unreadable
    files."""
    first = new_run(Mechanism.CORPUS_SCORE, setup={}, subject={}, results={"recall": 0.5})
    second = new_run(Mechanism.CORPUS_SCORE, setup={}, subject={}, results={"recall": 0.7})
    other = new_run(Mechanism.GATEWAY_TUNE, setup={}, subject={}, results={})
    paths = [save_run(r, tmp_path) for r in (second, first, other)]
    (tmp_path / "corpus-score" / "broken.json").write_text("{", encoding="utf-8")

    assert (
        [p.relative_to(tmp_path).parts[0] for p in paths],
        [r.results for r in load_runs(Mechanism.CORPUS_SCORE, tmp_path)],
        len(load_runs(root=tmp_path)),
    ) == (
        ["corpus-score", "corpus-score", "gateway-tune"],
        [{"recall": 0.5}, {"recall": 0.7}],
        3,
    )


def test_run_store_exposes_no_valkey_run_index() -> None:
    """The run store defines neither RunIndex nor RunIndexNotConfiguredError (#8999)."""
    attrs = dir(run_store)
    assert "RunIndex" not in attrs
    assert "RunIndexNotConfiguredError" not in attrs


def test_runs_are_recorded_locally_with_shared_false() -> None:
    """Recorded runs stay in the local data directory with shared set to False (#8999)."""
    saved = record_run(Mechanism.PROMPT_EVAL, setup={}, subject={}, results={"score": 1})

    assert saved.shared is False
    assert saved.path.is_file()
    assert len(load_runs(Mechanism.PROMPT_EVAL)) == 1


def test_ai_runs_help_lists_no_reindex_subcommand() -> None:
    """The `devops ai runs` command group has no `reindex` subcommand (#8999)."""
    result = cli.invoke(app, ["ai", "runs", "--help"])

    assert result.exit_code == 0
    assert "reindex" not in result.output


def test_ai_runs_connect_exits_one_and_names_local_run_store() -> None:
    """`devops ai runs connect` exits 1 and names the local run store (#8999)."""
    result = cli.invoke(app, ["ai", "runs", "connect"])

    assert result.exit_code == 1
    assert "local run store" in result.output.lower()


def test_manifests_by_stack_drops_valkey_runs() -> None:
    """No stack in MANIFESTS_BY_STACK lists llm/valkey-runs.yaml (#8999)."""
    all_paths = [p.as_posix() for paths in MANIFESTS_BY_STACK.values() for p in paths]
    assert "llm/valkey-runs.yaml" not in all_paths


def test_prompt_evaluations_are_kept_and_json_output_stays_parseable(tmp_path: Path) -> None:
    """Verify a prompt evaluation is kept by dataset content, announcing on stderr under --json."""
    dataset = tmp_path / "feedback.jsonl"
    record = {"title": "A finding", "status": "VERIFIED", "location": "src/app.py:1"}
    dataset.write_text(json.dumps(record | {"persona": "devsecops"}) + "\n", encoding="utf-8")

    result = cli.invoke(app, ["ai", "prompt-eval", "--json", "--dataset", str(dataset)])
    (kept,) = load_runs(Mechanism.PROMPT_EVAL)

    assert (
        result.exit_code,
        json.loads(result.stdout)["dataset_digest"] == kept.subject["dataset_digest"],
        "Saved prompt-eval run" in result.stderr,
    ) == (0, True, True)


def test_ai_benchmarks_are_kept_and_dry_runs_are_not(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify a task benchmark is kept with its models and tasks, and a dry run measures nothing
    worth keeping."""
    from devops_cli.ai.benchmark.runner import BenchmarkRunner
    from devops_cli.models.benchmark import BenchmarkReport

    args = ["ai", "benchmark", "--models", "m2,m1", "--tasks", "security", "--format", "json"]
    dry = cli.invoke(app, [*args, "--dry-run"])
    monkeypatch.setattr(
        BenchmarkRunner,
        "execute",
        lambda self: BenchmarkReport(
            session_id="b", models_evaluated=self.models, tasks_run=self.tasks
        ),
    )
    real = cli.invoke(app, args)
    (kept,) = load_runs(Mechanism.AI_BENCHMARK)

    assert (
        (dry.exit_code, real.exit_code),
        kept.setup["models"],
        kept.subject["kind"],
        len(kept.subject["tasks"]) > 0,
    ) == ((0, 0), ["m1", "m2"], "tasks", True)


def test_an_installed_package_reports_no_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_fake: GitFake
) -> None:
    """Verify a package outside a devops-cli checkout, such as one in a project's virtual
    environment, does not claim that project's commit."""
    package = tmp_path / "site-packages" / "devops_cli" / "ai"
    package.mkdir(parents=True)
    (tmp_path / ".git").mkdir()
    git_fake.answer(
        lambda call: bool(
            call.argv and "rev-parse" in call.argv and "--show-toplevel" in call.argv
        ),
        ProcessAnswer(returncode=0, stdout=f"{tmp_path}\n"),
    )
    monkeypatch.setattr(run_store, "__file__", str(package / "run_store.py"))

    assert run_store.source_commit() is None


def test_get_run_rejects_path_traversal_and_invalid_ids(tmp_path: Path) -> None:
    """Verify get_run returns None on empty IDs or path traversal characters."""
    assert (
        get_run("", root=tmp_path),
        get_run("../../etc/passwd", root=tmp_path),
        get_run("sub/dir/id", root=tmp_path),
        get_run("..\\win\\path", root=tmp_path),
    ) == (None, None, None, None)


def test_get_run_rejects_trailing_newline_without_globbing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify get_run returns None without globbing when run_id has a trailing newline."""

    def _fail_glob(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Path.glob was called for invalid run_id")

    monkeypatch.setattr(Path, "glob", _fail_glob)
    assert get_run("abc\n", root=tmp_path) is None


def test_get_run_retrieves_saved_run(tmp_path: Path) -> None:
    """Verify get_run retrieves an existing run record by id or prefix."""
    record = new_run(
        Mechanism.PROMPT_EVAL,
        setup={"a": 1},
        subject={"s": 1},
        results={"score": 100},
    )
    save_run(record, root=tmp_path)

    retrieved = get_run(record.run_id, root=tmp_path)
    prefix_retrieved = get_run(record.run_id[:8], root=tmp_path)

    assert (
        retrieved is not None,
        retrieved.run_id if retrieved else "",
        prefix_retrieved is not None,
        prefix_retrieved.run_id if prefix_retrieved else "",
    ) == (True, record.run_id, True, record.run_id)


def test_a_review_setup_names_the_analysis_model_and_sampling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the setup records the analysis task's model, its pool alone and its sampling, not
    the base `ai` model's (#413)."""
    settings = load_settings().model_copy(deep=True)
    settings.ai.provider, settings.ai.model = "gateway", "devops-chat"
    settings.ai.tasks.analysis = AITaskOverride(
        provider="gateway", model="devops-coder", temperature=0.3, top_p=0.8
    )
    monkeypatch.setattr("devops_cli.config.settings.load_settings", lambda: settings)
    pool = [{"backend": "backend-a", "model": "ollama_chat/qwen3.8:27b", "weight": 1}]
    monkeypatch.setattr(run_store, "gateway_pool", lambda task: pool)

    setup = run_store.review_setup()

    assert (setup["models"], setup["pools"], setup["sampling"]) == (
        {
            "analysis": "gateway/devops-coder",
            "verification": "gateway/devops-chat",
            "compose": "gateway/devops-chat",
        },
        {"devops-chat": pool, "devops-coder": pool},
        {
            "analysis": {
                "temperature": 0.3,
                "top_p": 0.8,
                "max_tokens": None,
                "reasoning_effort": None,
                "use_model_sampling": False,
            },
            "verification": {
                "temperature": 0.1,
                "top_p": 0.95,
                "max_tokens": None,
                "reasoning_effort": None,
                "use_model_sampling": False,
            },
            "compose": {
                "temperature": 0.1,
                "top_p": 0.95,
                "max_tokens": None,
                "reasoning_effort": None,
                "use_model_sampling": False,
            },
        },
    )


def test_unpinned_groups_are_those_serving_more_than_one_model() -> None:
    """Verify a group is unpinned only when its known pool serves two or more models (#413)."""
    one, other = {"model": "ollama_chat/qwen3.8:27b"}, {"model": "ollama_chat/gpt-oss:20b"}
    setup = {"pools": {"mixed": [one, other], "pinned": [one, one], "unknown": None}}

    assert (run_store.unpinned_groups(setup), run_store.unpinned_groups({})) == ({"mixed": 2}, {})
