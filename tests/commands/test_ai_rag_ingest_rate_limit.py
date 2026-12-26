"""`devops ai rag ingest` waits on the gateway embedding request limit (#11560).

The scheduled ingest pass embeds a repository against the real embedding engine and a fake
gateway. A gateway that answers HTTP 429 with `Retry-After` waits and embeds the batch in the same
run. A gateway that is down still stops the run after three failed batches in a row.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tests.support.embedding_replies import gateway_reply, inputs
from tests.support.fakes.http import WebFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "owner/repo"
COLLECTION = "devops_rag"


def _configure(config: Callable[..., Path], tmp_path: Path, *, concurrency: int = 4) -> None:
    config(
        ai={
            "provider": "gateway",
            "gateway_url": "http://example.com:4000/v1",
            "allow_private_network": True,
            "gateway_concurrency": {"embedding": concurrency},
            "tasks": {"embedding": {"model": "bge-m3:latest"}},
        },
        qdrant={"url": "http://127.0.0.1:6333"},
        service={"repos": [REPO]},
        data={"rag_dir": str(tmp_path / "rag")},
    )


def _script_ingest(gh_edge: ProcessFake, files: dict[str, str]) -> None:
    """Answer the visibility, the head and the clone that writes the files of the repository."""
    gh_edge.answer(
        lambda call: "graphql" in call.argv,
        ProcessAnswer(stdout=json.dumps({"data": {"r0": {"isPrivate": False}}})),
    )
    gh_edge.answer(
        lambda call: "ls-remote" in call.argv,
        ProcessAnswer(stdout="ref: refs/heads/main\tHEAD\nabc1234567890\tHEAD\n"),
    )

    def clone(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        tree = Path(call.argv[-1])
        tree.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        return subprocess.CompletedProcess(list(call.argv), 0, stdout="", stderr="")

    gh_edge.answer(["git", "clone"], ProcessAnswer(side_effect=clone))


def _answers_gateway(web: WebFake, status: Callable[[int, list[str]], int]) -> list[list[str]]:
    """Answer the dimension probe with 200 and count each batch POST, whose status `status` gives."""
    batches: list[list[str]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        texts = inputs(request)
        if texts == ["probe"]:
            return gateway_reply(request)
        batches.append(texts)
        status_code = status(len(batches), texts)
        if status_code == 429:
            return httpx2.Response(
                429,
                headers={"retry-after": "60"},
                text="Rate limit exceeded: Limit type: requests",
            )
        if status_code == 503:
            return httpx2.Response(503, text="Service Unavailable")
        return gateway_reply(request)

    web.serve(answer)
    return batches


def test_a_gateway_429_waits_and_the_ingest_ends_with_status_0_in_one_run(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    qdrant: Any,
    web: WebFake,
    clock: Any,
    gh_edge: ProcessFake,
    tmp_path: Path,
) -> None:
    """The first two batch POSTs get HTTP 429 with `Retry-After: 60`, and the third gets a vector."""
    _configure(config, tmp_path)
    files = {f"f{index}.py": f"def f{index}():\n    return {index}\n" for index in range(3)}
    _script_ingest(gh_edge, files)
    batches = _answers_gateway(web, lambda count, _texts: 429 if count <= 2 else 200)

    result = cli("ai", "rag", "ingest")

    assert result.exit_code == 0, result.output
    assert len(batches) == 3
    assert [wait for wait in clock.waits if wait == 60.0] == [60.0, 60.0]
    assert all(len(texts) == 3 and sorted(texts) == sorted(batches[0]) for texts in batches)
    assert qdrant.count_points(COLLECTION) == 3
    assert {point["payload"]["file_path"] for point in qdrant.collections[COLLECTION]} == {
        name for name in files
    }


def test_a_down_gateway_ends_the_ingest_after_three_failed_batches_in_a_row(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    qdrant: Any,
    web: WebFake,
    clock: Any,
    gh_edge: ProcessFake,
    tmp_path: Path,
) -> None:
    """The first of five batches embeds, and each later POST gets HTTP 503. The run stops after the
    fourth batch, sends nothing for the fifth and exits 75."""
    _configure(config, tmp_path, concurrency=1)
    files = {f"f{index}.py": f"def f{index}():\n    return {index}\n" for index in range(160)}
    _script_ingest(gh_edge, files)
    batches = _answers_gateway(web, lambda count, _texts: 200 if count == 1 else 503)

    result = cli("ai", "rag", "ingest")

    assert result.exit_code == 75, result.output
    assert (len(batches), qdrant.count_points(COLLECTION)) == (7, 32)


def test_rag_index_does_not_wait_for_the_gateway_limit(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    qdrant: Any,
    web: WebFake,
    clock: Any,
    gh_edge: ProcessFake,
    tmp_path: Path,
) -> None:
    """A person who runs `devops ai rag index` gets the error of the limit after the two attempts of
    the batch, and not after a wait of minutes."""
    _configure(config, tmp_path)
    gh_edge.answer(["git"], ProcessAnswer(stderr="fatal: not a git repository", returncode=128))
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "one.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    batches = _answers_gateway(web, lambda count, _texts: 429 if count <= 2 else 200)

    result = cli("ai", "rag", "index", str(tree), "--project", "scratch")

    assert result.exit_code == 75, result.output
    assert len(batches) == 2
    assert 60.0 not in clock.waits
