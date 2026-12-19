"""`devops ai rag`: arguments, output and exit codes, over the Qdrant, embedder and web fakes."""

from __future__ import annotations

import json
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import rag_collection_name
from devops_cli.core.command_resolver import resolve_devops_argv
from devops_cli.lang import MESSAGES
from tests.support.embedding_replies import ollama_reply, serve
from tests.support.fakes.http import WebFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.qdrant import seed_chunk
from tests.support.gh_process import answer_gh, gh_argv

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

RAG = ("ai", "rag")


@pytest.fixture(autouse=True)
def _workspace_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run in the test's directory: the index cache is a relative `.data/rag` of the working dir."""
    monkeypatch.chdir(tmp_path)


def _app(tmp_path: Path) -> Path:
    (tmp_path / "app.py").write_text("def run_app():\n    print('app running')\n", encoding="utf-8")
    return tmp_path


def test_index_dry_run_prints_the_plan_and_makes_no_request(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    result = cli("--dry-run", *RAG, "index", str(_app(tmp_path)))

    assert (result.exit_code, "Plan for AI RAG index" in result.output) == (0, True)
    assert (qdrant.calls, embedder.calls) == ([], [])


def test_query_dry_run_prints_the_plan_and_makes_no_request(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    result = cli("--dry-run", *RAG, "query", "how to deploy pods")

    assert (result.exit_code, "Plan for AI RAG query" in result.output) == (0, True)
    assert (qdrant.calls, embedder.calls) == ([], [])


def test_status_lists_each_collection_with_its_points(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    for number in range(3):
        seed_chunk(qdrant, embedder, f"def f{number}(): pass", file_path=f"src/f{number}.py")

    result = cli(*RAG, "status")

    assert result.exit_code == 0
    assert "RAG Vector Store Status" in result.output
    assert "devops_rag" in result.output
    assert ("Code Collection" in result.output, "Docs Collection" in result.output) == (
        False,
        False,
    )
    assert "fake-embed-model" in result.output
    assert "3" in result.output


def test_clear_deletes_unified_collection(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    seed_chunk(qdrant, embedder, "def f(): pass")
    qdrant.ensure_collection("devops_rag", 4)

    result = cli(*RAG, "clear", "--force")

    assert result.exit_code == 0
    assert "Cleared collection" in result.output
    assert qdrant.collections == {}


def _deleted_collections(qdrant: Any) -> list[str]:
    """The name of each collection that a `delete_collection` call named, in order."""
    return [call[1][0] for call in qdrant.calls if call[0] == "delete_collection"]


def test_clear_deletes_the_one_rag_collection_and_no_other(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    """The collections of an earlier layout stay: the command removes `devops_rag` with one call,
    and a later step removes the others (#9636)."""
    for name in (rag_collection_name(), "devops_code", "devops_docs"):
        qdrant.ensure_collection(name, embedder.dimension)

    result = cli(*RAG, "clear", "--force")

    assert (result.exit_code, _deleted_collections(qdrant), sorted(qdrant.collections)) == (
        0,
        [rag_collection_name()],
        ["devops_code", "devops_docs"],
    )


def test_clear_without_force_deletes_nothing_when_the_answer_is_no(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    qdrant.ensure_collection(rag_collection_name(), embedder.dimension)

    result = cli(*RAG, "clear", input="n\n")

    assert (result.exit_code, _deleted_collections(qdrant), list(qdrant.collections)) == (
        0,
        [],
        [rag_collection_name()],
    )
    assert "Operation cancelled" in result.output


def test_clear_without_force_deletes_the_collection_when_the_answer_is_yes(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    qdrant.ensure_collection(rag_collection_name(), embedder.dimension)

    result = cli(*RAG, "clear", input="y\n")

    assert (result.exit_code, _deleted_collections(qdrant), qdrant.collections) == (
        0,
        [rag_collection_name()],
        {},
    )


@pytest.mark.parametrize(
    "arguments", [("clear", "--force"), ("query", "run_app")], ids=["clear", "query"]
)
def test_clear_and_query_exit_1_when_the_store_is_down(
    cli: Callable[..., Any], qdrant: Any, embedder: Any, arguments: tuple[str, ...]
) -> None:
    """A store that does not answer stops the command before it asks, deletes or embeds anything,
    and the message names the address of the store."""
    qdrant.refusing = True

    result = cli(*RAG, *arguments)

    assert (result.exit_code, qdrant.base_url in result.output) == (1, True)
    assert (_deleted_collections(qdrant), embedder.calls) == ([], [])


def test_a_missing_qdrant_address_stops_each_command_with_the_setting_to_set(
    cli: Callable[..., Any], isolate_devops_cli_config: Path, tmp_path: Path
) -> None:
    config = isolate_devops_cli_config
    config.write_text(
        config.read_text(encoding="utf-8").replace("qdrant:\n  url: http://localhost:6333\n", ""),
        encoding="utf-8",
    )

    results = [
        cli(*RAG, "index", str(tmp_path)),
        cli(*RAG, "query", "run_app"),
        cli(*RAG, "status"),
        cli(*RAG, "clear", "--force"),
    ]

    assert [
        (result.exit_code, "devops config set qdrant.url <url>" in result.output)
        for result in results
    ] == [(1, True)] * 4


def test_index_stores_the_workspace_and_reports_it(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "test_proj")

    assert result.exit_code == 0
    assert "Indexed 1 files" in result.output
    assert {p["payload"]["project_name"] for p in qdrant.collections["devops_rag"]} == {"test_proj"}


@pytest.mark.usefixtures("clock")
def test_index_with_a_batch_that_fails_each_try_exits_75_and_names_its_file(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    """The run indexes the other files, then exits 75 with the file it did not index, so that a job
    retries (#6717, #9373)."""
    (tmp_path / "other.py").write_text("def other():\n    return 1\n", encoding="utf-8")

    def time_out_other(texts: list[str], is_query: bool) -> None:
        if any("def other" in text for text in texts):
            raise EmbeddingsError("Gateway 504 Gateway Timeout", status=504, is_transient=True)

    embedder.batch_size = 1
    embedder.before_embed = time_out_other

    result = cli(*RAG, "index", str(_app(tmp_path)))

    assert (result.exit_code, "other.py" in result.output, "Gateway 504" in result.output) == (
        75,
        True,
        True,
    )
    assert {p["payload"]["file_path"] for p in qdrant.collections["devops_rag"]} == {"app.py"}


def test_index_reports_the_files_it_pruned(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    workspace = _app(tmp_path)
    (workspace / "gone.py").write_text("def gone(): pass\n", encoding="utf-8")
    cli(*RAG, "index", str(workspace))
    (workspace / "gone.py").unlink()

    result = cli(*RAG, "index", str(workspace))

    assert (result.exit_code, "pruned 1 deleted file(s)" in result.output) == (0, True)


def test_query_prints_the_matches(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    cli(*RAG, "index", str(_app(tmp_path)))

    result = cli(*RAG, "query", "run_app", "--top-k", "3")

    assert result.exit_code == 0
    assert "RAG Semantic Search" in result.output
    assert "app.py" in result.output


def test_query_searches_the_one_collection(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    cli(*RAG, "index", str(_app(tmp_path)))
    qdrant.calls.clear()

    result = cli(*RAG, "query", "run_app", "--category", "code")

    searched = {call[1][0] for call in qdrant.calls if call[0] == "search_points"}
    assert (result.exit_code, searched) == (0, {rag_collection_name()})


def test_query_without_a_match_warns(cli: Callable[..., Any], qdrant: Any, embedder: Any) -> None:
    qdrant.ensure_collection(rag_collection_name(), embedder.dimension)

    result = cli(*RAG, "query", "run_app")

    assert (result.exit_code, "No matching code/documentation" in result.output) == (0, True)


def test_query_without_an_index_exits_1_and_names_the_fix(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    """A store with no RAG collection is no empty result: the command exits 1 with the fix, and
    creates no collection (#9636)."""
    result = cli(*RAG, "query", "run_app")

    assert (
        result.exit_code,
        MESSAGES.rag.index_unavailable in result.output,
        qdrant.collections,
    ) == (
        1,
        True,
        {},
    )


@pytest.mark.parametrize(
    "arguments",
    [
        ("index", ".", "--collection", "other"),
        ("query", "run_app", "--collection", "other"),
        ("query", "run_app", "--min-score", "0.5"),
        ("clear", "--collection", "other"),
        ("ingest", "--collection", "other"),
    ],
)
def test_the_options_of_a_second_collection_and_a_score_cutoff_are_gone(
    cli: Callable[..., Any], qdrant: Any, embedder: Any, arguments: tuple[str, ...]
) -> None:
    """One collection serves each command, and a fused score has no cutoff: `--collection` and
    `--min-score` are no options (#9636)."""
    result = cli(*RAG, *arguments)

    assert (result.exit_code, qdrant.collections) == (2, {})


def test_query_does_not_widen_access_with_a_project(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    """`--project` narrows the search. A private chunk of the named project stays hidden when the
    run has no task repository (#9636)."""
    seed_chunk(
        qdrant,
        embedder,
        "closed notes",
        file_path="docs/closed.md",
        project_name="owner/closed",
        visibility="private",
    )

    result = cli(*RAG, "query", "closed notes", "--project", "owner/closed")

    assert (result.exit_code, "docs/closed.md" in result.output) == (0, False)


def test_query_sends_the_project_and_the_file_that_its_options_name(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    """`--project` and `--file` reach the filter of the search. The access rule stays in the
    filter beside them (#9636)."""
    qdrant.ensure_collection(rag_collection_name(), embedder.dimension)

    result = cli(*RAG, "query", "run_app", "--project", "owner/open", "--file", "src/a.py")

    filters = [c[2]["filter_payload"] for c in qdrant.calls if c[0] == "search_points"]
    assert result.exit_code == 0
    assert [(f["project_name"], f["file_path"], f["any_of"]) for f in filters] == [
        ("owner/open", "src/a.py", [{"visibility": "public"}])
    ]


def test_query_returns_the_points_of_the_named_file_only(
    cli: Callable[..., Any], qdrant: Any, embedder: Any
) -> None:
    for name in ("a", "b"):
        seed_chunk(qdrant, embedder, "def run_app(): pass", file_path=f"src/{name}.py")

    result = cli(*RAG, "query", "def run_app(): pass", "--file", "src/a.py")

    assert (result.exit_code, "src/a.py" in result.output, "src/b.py" in result.output) == (
        0,
        True,
        False,
    )


def test_explain_prints_the_explanation(cli: Callable[..., Any]) -> None:
    assert cli(*RAG, "--explain").exit_code == 0


def test_index_of_a_missing_path_exits_1(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    assert cli(*RAG, "index", str(tmp_path / "nonexistent_dir")).exit_code == 1


def test_an_unreachable_qdrant_tip_names_a_deploy_command_the_cli_accepts(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    """`index` prints the one Qdrant tip, and its quoted command resolves.

    The tip read `devops k8s deploy-stack llm`, which deploy-stack rejects: it takes the stack
    only as `--stack`.
    """
    qdrant.refusing = True
    result = cli(*RAG, "index", str(tmp_path))

    tip = MESSAGES.rag.cannot_connect_qdrant.format(url=qdrant.base_url)
    quoted = shlex.split(shlex.split(tip)[-1])
    assert (
        result.exit_code,
        "devops k8s deploy-stack --stack llm" in result.output,
        quoted,
        resolve_devops_argv(quoted[1:]),
    ) == (1, True, ["devops", "k8s", "deploy-stack", "--stack", "llm"], None)


MODEL_ERROR = "Embedding model m produced no embeddings: x answered HTTP 400"


def test_index_and_query_fail_with_the_embedding_error(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    """Index and query exit 1 with the error, and no traceback."""
    embedder.fail(MODEL_ERROR)

    results = [cli(*RAG, "index", str(_app(tmp_path))), cli(*RAG, "query", "run_app")]

    assert [(r.exit_code, MODEL_ERROR in r.output, type(r.exception)) for r in results] == [
        (1, True, SystemExit)
    ] * 2


def test_drift_of_an_unindexed_workspace_fails_on_demand_and_reports_json(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any, process_fake: ProcessFake
) -> None:
    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="not a git repository"))

    result = cli(*RAG, "drift", str(_app(tmp_path)), "--fail-on-drift", "--json")

    data = json.loads(result.output)
    assert (result.exit_code, data["new_files"], data["drift_score"] > 0) == (1, ["app.py"], True)


def test_drift_of_an_indexed_workspace_is_clean(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any, process_fake: ProcessFake
) -> None:
    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="not a git repository"))
    workspace = _app(tmp_path)
    cli(*RAG, "index", str(workspace))

    result = cli(*RAG, "drift", str(workspace), "--fail-on-drift")

    assert (result.exit_code, "RAG Index Drift" in result.output, "Clean" in result.output) == (
        0,
        True,
        True,
    )


def test_drift_with_auto_sync_indexes_what_changed(
    cli: Callable[..., Any],
    config: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    web: WebFake,
    process_fake: ProcessFake,
) -> None:
    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="not a git repository"))
    config(ai={"provider": "ollama", "ollama_urls": ["http://example.com:11434"]})
    serve(web, ollama_reply)

    result = cli(*RAG, "drift", str(_app(tmp_path)), "--auto-sync")

    assert (result.exit_code, "Auto-synced 1 file(s)" in result.output) == (0, True)
    assert {p["payload"]["file_path"] for p in qdrant.collections["devops_rag"]} == {"app.py"}


def test_drift_with_auto_sync_fails_with_the_embedding_error(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    web: WebFake,
    config: Callable[..., Any],
    process_fake: ProcessFake,
) -> None:
    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="not a git repository"))
    config(ai={"provider": "ollama", "ollama_urls": ["http://example.com:11434"]})
    serve(web, lambda request: httpx2.Response(400, json={"error": "bad request"}))

    result = cli(*RAG, "drift", str(_app(tmp_path)), "--auto-sync")

    assert (result.exit_code, "answered HTTP 400" in result.output) == (1, True)


def test_drift_fails_with_the_error_when_the_store_cannot_count_the_points(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any, process_fake: ProcessFake
) -> None:
    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="not a git repository"))
    workspace = _app(tmp_path)
    cli(*RAG, "index", str(workspace))
    qdrant.fail_operation("count_points")

    result = cli(*RAG, "drift", str(workspace))

    assert (result.exit_code, "Simulated count_points failure" in result.output) == (1, True)


def test_drift_json_has_no_kb_keys_when_clean(
    cli: Any, tmp_path: Path, qdrant: Any, embedder: Any, process_fake: ProcessFake
) -> None:
    """`devops ai rag drift --json` omits KB drift fields (#8438)."""
    process_fake.answer("git", ProcessAnswer(returncode=128, stderr="not a git repository"))
    workspace = _app(tmp_path)
    qdrant.collections.clear()
    cli(*RAG, "index", str(workspace))

    result = cli(*RAG, "drift", str(workspace), "--json")
    data = json.loads(result.output)

    assert result.exit_code == 0
    assert {
        "kb_drift",
        "installed_kb_digest",
        "recorded_kb_digest",
    }.isdisjoint(data)


def test_index_rejects_removed_include_kb_option_and_index_kb_subcommand(
    cli: Any, tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    """`--include-kb` on `index` and the `index-kb` subcommand are removed (#8438)."""
    include_kb_result = cli(*RAG, "index", str(_app(tmp_path)), "--include-kb")
    index_kb_result = cli(*RAG, "index-kb")

    assert (
        include_kb_result.exit_code,
        "--include-kb" in include_kb_result.output,
        index_kb_result.exit_code,
        "index-kb" in index_kb_result.output,
        qdrant.collections,
    ) == (2, True, 2, True, {})


def test_status_collections_table_has_no_kb_digest_column(
    cli: Any, qdrant: Any, embedder: Any
) -> None:
    """`devops ai rag status` omits KB digest from the collections table (#8438)."""
    qdrant.collections["devops_docs"] = [
        {
            "id": "doc-1",
            "vector": [0.1, 0.2, 0.3, 0.4],
            "payload": {
                "file_path": "guide.md",
                "embedding_model": embedder.model,
                "indexed_at": "2026-11-22T04:43:12.093718+00:00",
                "kb_digest": "deadbeef1234",
            },
        },
        {
            "id": "doc-2",
            "vector": [0.2, 0.3, 0.4, 0.5],
            "payload": {
                "file_path": "guide2.md",
                "embedding_model": embedder.model,
                "indexed_at": "2026-11-22T14:31:05.512000+00:00",
            },
        },
    ]

    result = cli(*RAG, "status")

    assert (
        result.exit_code,
        "KB Digest" not in result.output,
        "deadbeef1234" not in result.output,
        "2026-11-22 14:31:05" in result.output,
        "04:43:12" not in result.output,
    ) == (0, True, True, True, True)


GITHUB_ORIGIN = "git@github.com:owner/closed.git"
PRIVATE_ANSWER = ProcessAnswer(stdout='{"visibility": "private"}')
PUBLIC_ANSWER = ProcessAnswer(stdout='{"visibility": "public"}')


def _origin_listing(url: str) -> ProcessAnswer:
    """The answer of `git remote -v` for a checkout whose origin fetches from and pushes to `url`."""
    return ProcessAnswer(stdout=f"origin\t{url} (fetch)\norigin\t{url} (push)\n")


def _answer_remotes(process_fake: ProcessFake, answer: ProcessAnswer) -> None:
    """Answer each `git remote -v` command with `answer`."""
    process_fake.answer(lambda call: call.argv[-2:] == ("remote", "-v"), answer)


def _answer_ssh(
    process_fake: ProcessFake,
    answer: ProcessAnswer | Callable[[ProcessCall], ProcessAnswer],
) -> None:
    """Answer each `ssh -G` command with `answer`."""
    process_fake.answer(lambda call: call.argv[:2] == ("ssh", "-G"), answer)


def _ssh_names(hostname: str) -> ProcessAnswer:
    """The answer of `ssh -G` for a host that the SSH configuration maps to `hostname`."""
    return ProcessAnswer(stdout=f"user git\nhostname {hostname}\nport 22\n")


def _ssh_without_alias(call: ProcessCall) -> ProcessAnswer:
    """The answer of `ssh -G` for a host with no alias: the host is its own name."""
    return _ssh_names(call.argv[-1])


def _ssh_argv(process_fake: ProcessFake) -> list[list[str]]:
    """The arguments of each `ssh` command that the fake saw, in order."""
    return [list(call.argv[1:]) for call in process_fake.calls if call.argv[:1] == ("ssh",)]


def _checkout_of(
    process_fake: ProcessFake,
    root: Path,
    gh: ProcessAnswer,
    origin: str = GITHUB_ORIGIN,
    repository: str = "owner/closed",
) -> None:
    """Make `root` a git checkout with the origin `origin`, and make GitHub answer with `gh` for
    `repository`. A host with no alias in the SSH configuration is its own name."""
    (root / ".git").mkdir()
    _answer_remotes(process_fake, _origin_listing(origin))
    _answer_ssh(process_fake, _ssh_without_alias)
    answer_gh(
        process_fake,
        "api",
        f"repos/{repository}",
        stdout=gh.stdout,
        stderr=gh.stderr,
        returncode=gh.returncode,
    )


def _stored_visibilities(qdrant: Any) -> set[str]:
    return {p["payload"]["visibility"] for p in qdrant.collections[rag_collection_name()]}


@pytest.mark.parametrize(
    ("gh", "stored"),
    [
        (ProcessAnswer(stdout='{"visibility": "public"}'), "public"),
        (ProcessAnswer(stdout='{"visibility": "private"}'), "private"),
        (ProcessAnswer(stdout='{"visibility": "internal"}'), "private"),
        (ProcessAnswer(returncode=1, stderr="HTTP 404"), "private"),
        (ProcessAnswer(stdout="not json"), "private"),
    ],
    ids=["public", "private", "internal", "failed-read", "unreadable-answer"],
)
def test_index_of_a_github_checkout_stores_the_visibility_that_github_reports(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    gh: ProcessAnswer,
    stored: str,
) -> None:
    """A checkout with a GitHub origin takes its visibility from GitHub, and a failed read gives
    `private`, so a private repository never reads as public (#9636)."""
    _checkout_of(gh_edge, tmp_path, gh)

    result = cli(*RAG, "index", str(_app(tmp_path)))

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (
        0,
        {stored},
        [["api", "repos/owner/closed"]],
    )


def test_index_of_a_path_with_no_checkout_keeps_the_public_visibility(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any, gh_edge: ProcessFake
) -> None:
    """A folder that is no git checkout has no repository to ask, so it keeps `public`, and the
    command asks GitHub nothing."""
    gh_edge.answer("git", ProcessAnswer(returncode=128, stderr="not a git repository"))

    result = cli(*RAG, "index", str(_app(tmp_path)))

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (0, {"public"}, [])


@pytest.mark.parametrize(
    "origin",
    [
        "https://github.com/owner/closed.git",
        "git@github.com:owner/closed.git",
        "ssh://git@github.com:22/owner/closed.git",
        "https://token@GitHub.com/owner/closed",
        "git@GitHub.com:owner/closed.git",
    ],
    ids=["https", "scp-style", "ssh-with-port", "url-with-upper-case-host", "scp-with-upper-case"],
)
def test_index_reads_the_visibility_from_github_for_each_form_of_a_github_origin(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    origin: str,
) -> None:
    """The host of the origin decides: each form of a `github.com` URL asks GitHub for the
    repository `owner/closed` (#9636)."""
    _checkout_of(gh_edge, tmp_path, PRIVATE_ANSWER, origin)

    result = cli(*RAG, "index", str(_app(tmp_path)))

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (
        0,
        {"private"},
        [["api", "repos/owner/closed"]],
    )


@pytest.mark.parametrize(
    "origin",
    [
        "https://gitea.example.com/owner/closed.git",
        "git@gitlab.example.com:owner/closed.git",
        "ssh://git@git.example.org:2222/owner/closed.git",
        "https://github.com.example.com/owner/closed.git",
        "https://example.com/github.com/owner/closed.git",
    ],
    ids=["https", "scp-style", "ssh-with-port", "host-starts-with-github", "github-in-the-path"],
)
def test_index_of_an_origin_on_another_host_asks_github_nothing_and_keeps_public(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    origin: str,
) -> None:
    """A repository of another host is no repository of GitHub, even when GitHub holds a public
    repository with the same name. The command asks GitHub nothing and keeps `public` (#9636)."""
    _checkout_of(gh_edge, tmp_path, PUBLIC_ANSWER, origin)

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "owner/closed")

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (0, {"public"}, [])


@pytest.mark.parametrize(
    ("gh", "stored"),
    [(PRIVATE_ANSWER, "private"), (PUBLIC_ANSWER, "public")],
    ids=["private", "public"],
)
@pytest.mark.parametrize(
    "origin",
    [
        "ssh://git@ssh.github.com:443/o/n.git",
        "git@ssh.github.com:o/n.git",
        "https://www.github.com/o/n",
        "https://github.com./o/n",
        "git@github.com.:o/n.git",
    ],
    ids=["ssh-over-443", "scp-ssh-host", "www-host", "https-trailing-dot", "scp-trailing-dot"],
)
def test_index_reads_the_visibility_from_github_for_each_host_name_of_github(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    origin: str,
    gh: ProcessAnswer,
    stored: str,
) -> None:
    """GitHub has more than one host name: `ssh.github.com`, `www.github.com` and a name with a
    trailing dot. Each one asks GitHub for the repository `o/n`, and no `ssh -G` run is needed
    for it (#9636)."""
    _checkout_of(gh_edge, tmp_path, gh, origin, repository="o/n")

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "o/n")

    assert (
        result.exit_code,
        _stored_visibilities(qdrant),
        gh_argv(gh_edge),
        _ssh_argv(gh_edge),
    ) == (
        0,
        {stored},
        [["api", "repos/o/n"]],
        [],
    )


@pytest.mark.parametrize(
    "origin",
    ["git@gh-work:acme/closed.git", "ssh://git@gh-work/acme/closed.git"],
    ids=["scp-form", "ssh-url"],
)
@pytest.mark.parametrize("hostname", ["github.com", "ssh.github.com", "GitHub.com."])
def test_index_resolves_an_ssh_alias_that_names_github_and_asks_github(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    origin: str,
    hostname: str,
) -> None:
    """An alias of the SSH configuration of the user can name GitHub. `ssh -G` gives the real host,
    and GitHub answers for the repository `acme/closed`. A private repository stays private
    (#9636)."""
    _checkout_of(gh_edge, tmp_path, PRIVATE_ANSWER, origin, repository="acme/closed")
    _answer_ssh(gh_edge, _ssh_names(hostname))

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "acme/closed")

    assert (
        result.exit_code,
        _stored_visibilities(qdrant),
        gh_argv(gh_edge),
        _ssh_argv(gh_edge),
    ) == (
        0,
        {"private"},
        [["api", "repos/acme/closed"]],
        [["-G", "--", "gh-work"]],
    )


def test_index_of_an_ssh_alias_that_names_another_host_asks_github_nothing_and_keeps_public(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any, gh_edge: ProcessFake
) -> None:
    """An alias that resolves to a host that is not GitHub is a foreign repository, also when
    GitHub holds a public repository with the same name (#9636)."""
    _checkout_of(
        gh_edge, tmp_path, PUBLIC_ANSWER, "git@gh-work:acme/closed.git", repository="acme/closed"
    )
    _answer_ssh(gh_edge, _ssh_names("git.example.com"))

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "acme/closed")

    assert (
        result.exit_code,
        _stored_visibilities(qdrant),
        gh_argv(gh_edge),
        _ssh_argv(gh_edge),
    ) == (
        0,
        {"public"},
        [],
        [["-G", "--", "gh-work"]],
    )


SSH_FAILURES = [
    (ProcessAnswer(returncode=255, stderr="ssh: bad configuration option"), "status 255"),
    (ProcessAnswer(returncode=127, stderr="Executable 'ssh' not found in PATH"), "not found"),
    (ProcessAnswer(side_effect=subprocess.TimeoutExpired(cmd="ssh", timeout=5.0)), "timed out"),
    (ProcessAnswer(stdout="user git\nport 22\n"), "no host name"),
    (ProcessAnswer(stdout=""), "no host name"),
    (ProcessAnswer(stdout="hostname \n"), "no host name"),
]
SSH_FAILURE_IDS = ["exit-status", "ssh-missing", "timeout", "no-hostname-line", "empty", "blank"]


@pytest.mark.parametrize(("failure", "cause"), SSH_FAILURES, ids=SSH_FAILURE_IDS)
def test_index_of_an_ssh_origin_that_ssh_cannot_resolve_stores_private_and_names_the_cause(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    failure: ProcessAnswer,
    cause: str,
) -> None:
    """When `ssh -G` cannot answer, the host is not known. The points are `private`, the command
    asks GitHub nothing, and the warning names the cause (#9636)."""
    _checkout_of(
        gh_edge, tmp_path, PUBLIC_ANSWER, "git@gh-work:acme/closed.git", repository="acme/closed"
    )
    _answer_ssh(gh_edge, failure)

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "acme/closed")

    output = " ".join(result.output.split())
    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (
        0,
        {"private"},
        [],
    )
    assert (MESSAGES.rag.visibility_unread[:30] in output, cause in output) == (True, True)


@pytest.mark.parametrize(
    "origin",
    [
        "git@-oProxyCommand=touch:o/n.git",
        "ssh://git@-oProxyCommand=touch/o/n.git",
        "ssh://git@a b/o/n.git",
        "ssh://git@a\x07b/o/n.git",
        "ssh://git@a$(touch)b/o/n.git",
        "ssh:///o/n.git",
        "https://a..b/o/n.git",
        "git@a..b:o/n.git",
    ],
    ids=[
        "dash-scp",
        "dash-url",
        "space",
        "control-character",
        "shell-syntax",
        "no-host",
        "empty-label-url",
        "empty-label-scp",
    ],
)
def test_index_never_gives_ssh_a_host_name_that_is_no_plain_host_name(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    origin: str,
) -> None:
    """A host name from an origin must not become an option of `ssh`, and must not reach a
    `Match exec` line of the SSH configuration. `ssh` does not run. The points are `private`, and
    the warning says that the host is no plain host name (#9636)."""
    _checkout_of(gh_edge, tmp_path, PUBLIC_ANSWER, origin, repository="o/n")

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "o/n")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        _stored_visibilities(qdrant),
        gh_argv(gh_edge),
        _ssh_argv(gh_edge),
    ) == (
        0,
        {"private"},
        [],
        [],
    )
    assert (MESSAGES.rag.visibility_unread[:30] in output, "no plain host name" in output) == (
        True,
        True,
    )


@pytest.mark.parametrize(
    "origin",
    [
        "https://github.com.example.com/o/n.git",
        "https://notgithub.com/o/n.git",
        "https://github.com@example.com/o/n.git",
        "git@github.com.example.com:o/n.git",
        "git@notgithub.com:o/n.git",
        "github.com@example.com:o/n.git",
        "ssh://github.com@example.com/o/n.git",
    ],
    ids=[
        "https-suffix",
        "https-prefix",
        "https-user",
        "scp-suffix",
        "scp-prefix",
        "scp-user",
        "ssh-user",
    ],
)
def test_index_of_a_host_that_only_looks_like_github_stays_foreign_and_public(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    origin: str,
) -> None:
    """A host name that holds `github.com` in a longer name, or in the user part, is not GitHub.
    The command asks GitHub nothing and keeps `public` (#9636)."""
    _checkout_of(gh_edge, tmp_path, PRIVATE_ANSWER, origin, repository="o/n")

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "o/n")

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (0, {"public"}, [])


@pytest.mark.parametrize(
    "origin",
    [
        "https://gh-work/acme/closed.git",
        "http://gh-work/acme/closed.git",
        "git://gh-work/acme/closed.git",
        "/srv/git/closed.git",
        "../closed",
    ],
    ids=["https", "http", "git", "absolute-path", "relative-path"],
)
def test_index_of_an_origin_with_no_ssh_form_never_resolves_an_alias(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    origin: str,
) -> None:
    """An alias exists only in the SSH configuration. A web, git or path origin on another host is
    foreign: `ssh` does not run, GitHub gets no question, and the points stay `public`."""
    _checkout_of(gh_edge, tmp_path, PRIVATE_ANSWER, origin, repository="acme/closed")
    _answer_ssh(gh_edge, _ssh_names("github.com"))

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "acme/closed")

    assert (
        result.exit_code,
        _stored_visibilities(qdrant),
        gh_argv(gh_edge),
        _ssh_argv(gh_edge),
    ) == (
        0,
        {"public"},
        [],
        [],
    )


def test_index_of_a_checkout_with_no_origin_asks_github_nothing_and_keeps_public(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any, gh_edge: ProcessFake
) -> None:
    (tmp_path / ".git").mkdir()
    _answer_remotes(gh_edge, ProcessAnswer(stdout="upstream\thttps://github.com/a/b (fetch)\n"))

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "owner/closed")

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (0, {"public"}, [])


GIT_FAILURES = [
    ProcessAnswer(returncode=128, stderr="fatal: detected dubious ownership in repository"),
    ProcessAnswer(returncode=127, stderr="Executable 'git' not found in PATH"),
    ProcessAnswer(side_effect=subprocess.TimeoutExpired(cmd="git", timeout=30.0)),
]
GIT_FAILURE_IDS = ["dubious-ownership", "git-missing", "timeout"]


@pytest.mark.parametrize("failure", GIT_FAILURES, ids=GIT_FAILURE_IDS)
@pytest.mark.parametrize("dot_git", ["directory", "file"])
def test_index_of_a_checkout_that_git_cannot_read_stores_private(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    failure: ProcessAnswer,
    dot_git: str,
) -> None:
    """A path with a `.git` entry (a directory, or a file of a worktree) is a checkout. When git
    fails on it, the visibility is not known, so the points are `private` and the command asks
    GitHub nothing (#9636)."""
    if dot_git == "directory":
        (tmp_path / ".git").mkdir()
    else:
        (tmp_path / ".git").write_text("gitdir: ../elsewhere\n", encoding="utf-8")
    _answer_remotes(gh_edge, failure)

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "owner/closed")

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (
        0,
        {"private"},
        [],
    )
    assert MESSAGES.rag.visibility_unread[:30] in result.output


@pytest.mark.parametrize(
    "origin",
    ["https://[github.com/owner/closed.git", "https://github.com/owner", "git@github.com:a/b/c"],
    ids=["no-url", "one-segment", "three-segments"],
)
def test_index_of_a_checkout_with_an_origin_that_names_no_repository_stores_private(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    origin: str,
) -> None:
    """An origin that the URL parser refuses, or that is on GitHub with no `owner/name` path, names
    no repository to ask, so the visibility is not known."""
    (tmp_path / ".git").mkdir()
    _answer_remotes(gh_edge, _origin_listing(origin))

    result = cli(*RAG, "index", str(_app(tmp_path)), "--project", "owner/closed")

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (
        0,
        {"private"},
        [],
    )
    assert MESSAGES.rag.visibility_unread[:30] in result.output


def test_index_of_a_folder_inside_a_checkout_that_git_cannot_read_stores_private(
    cli: Callable[..., Any], tmp_path: Path, qdrant: Any, embedder: Any, gh_edge: ProcessFake
) -> None:
    """The `.git` entry may sit above the indexed folder: the checkout is the nearest folder
    upward that holds one."""
    (tmp_path / ".git").mkdir()
    subfolder = tmp_path / "packages" / "app"
    subfolder.mkdir(parents=True)
    _answer_remotes(gh_edge, GIT_FAILURES[0])

    result = cli(*RAG, "index", str(_app(subfolder)), "--project", "owner/closed")

    assert (result.exit_code, _stored_visibilities(qdrant), gh_argv(gh_edge)) == (
        0,
        {"private"},
        [],
    )


@pytest.mark.parametrize(
    ("gh", "project", "warns"),
    [
        (PRIVATE_ANSWER, [], True),
        (PRIVATE_ANSWER, ["--project", "closed"], True),
        (PRIVATE_ANSWER, ["--project", "owner/closed"], False),
        (PUBLIC_ANSWER, [], False),
    ],
    ids=["private-folder-name", "private-bare-project", "private-owner-name", "public-folder-name"],
)
def test_index_warns_when_private_points_carry_a_name_that_no_task_repository_matches(
    cli: Callable[..., Any],
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    gh_edge: ProcessFake,
    gh: ProcessAnswer,
    project: list[str],
    warns: bool,
) -> None:
    """A search shows private points only to a task whose repository equals the project name. A
    bare name matches no repository. The warning names the project, says that no task repository
    has that name, and says that no search reads the points. Without `--project`, the project is
    the name of the indexed folder (#9636)."""
    _checkout_of(gh_edge, tmp_path, gh)

    result = cli(*RAG, "index", str(_app(tmp_path)), *project)

    name = project[-1] if project else tmp_path.name
    output = " ".join(result.output.split())
    held = (
        f"The project {name} holds private points." in output,
        f"No task repository has the name {name}, so no search reads these points." in output,
        "Give the repository with --project owner/name." in output,
    )
    assert (result.exit_code, held) == (0, (warns,) * 3)
