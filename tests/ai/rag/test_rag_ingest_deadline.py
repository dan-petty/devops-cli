"""An ingest pass that runs out of time stops by itself before Argo ends its pod (#11750)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
import time_machine
from typer.testing import CliRunner

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.ai.rag.ingest import IngestResult, pass_end, run_ingest_pass
from devops_cli.commands.rag import app
from devops_cli.config.settings import Settings
from devops_cli.telemetry.instruments import RAG_INGEST_LAST_SUCCESS_TIMESTAMP, Instrument
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.ai.rag.test_rag_ingest import (
    FixedVectorEngine,
    _make_bare_remote,
    _make_fake_gh_runner,
)
from tests.support.fakes.qdrant import FakeQdrantClient

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
COLLECTION = "devops_rag"
# One, two and two chunks, so a count of files is no count of chunks.
THREE_FILES = {
    "f0.py": "def f0(): pass\n",
    "f1.py": "def f1(): pass\n\n\ndef g1(): pass\n",
    "f2.py": "def f2(): pass\n\n\ndef g2(): pass\n",
}


class _SlowEngine(FixedVectorEngine):
    """An engine that needs one hour for each batch of one chunk, and refuses the text `refused`."""

    def __init__(self, clock: time_machine.Traveller, *, refused: str = "-") -> None:
        super().__init__(batch_size=1)
        self._clock = clock
        self._refused = refused

    def _dispatch_embed(self, prefixed_miss: list[str]) -> list[list[float]]:
        self._clock.shift(timedelta(hours=1))
        if any(self._refused in text for text in prefixed_miss):
            raise EmbeddingsError("Gateway 400 Bad Request", status=400)
        return super()._dispatch_embed(prefixed_miss)


class _Passes:
    """Runs passes over one store. Each pass has a new data folder, as each pod of Argo has."""

    def __init__(self, tmp_path: Path, repos: dict[str, dict[str, str]]) -> None:
        self.tmp_path = tmp_path
        self.qdrant = FakeQdrantClient()
        self.count = 0
        self.urls = {
            repo: f"file://{_make_bare_remote(tmp_path / f'{n}.git', files)}"
            for n, (repo, files) in enumerate(repos.items())
        }

    def run(
        self,
        engine: FixedVectorEngine,
        *,
        only: list[str] | None = None,
        hours: float = 100,
        private: tuple[str, ...] = (),
    ) -> list[IngestResult]:
        self.count += 1
        rag_dir = self.tmp_path / f"rag{self.count}"
        return run_ingest_pass(
            settings=Settings(
                service={"repos": list(self.urls)},
                qdrant={"url": "http://example.com:6333"},
                data={"rag_dir": rag_dir},
            ),
            repo_filter=only,
            data_dir=rag_dir,
            remote_urls=self.urls,
            gh_runner=_make_fake_gh_runner(dict.fromkeys(private, "private")),
            indexer=self.indexer(engine, rag_dir),
            stop_at=datetime.now(UTC) + timedelta(hours=hours),
        )

    def indexer(self, engine: FixedVectorEngine, rag_dir: Path) -> WorkspaceIndexer:
        return WorkspaceIndexer(
            qdrant=cast(Any, self.qdrant),
            embedder=engine,
            collection=COLLECTION,
            cache_dir=rag_dir,
        )

    def files(self, repo: str, field: str = "file_path") -> set[str]:
        points = self.qdrant.collections[COLLECTION]
        return {p["payload"][field] for p in points if p["payload"]["project_name"] == repo}

    def state(self, repo: str) -> dict[str, Any]:
        return self.indexer(FixedVectorEngine(), self.tmp_path).read_project_state(repo)


def _runs(repo: str, result: str) -> float:
    return GLOBAL_METRICS.get_counter(
        "devops_cli_rag_ingest_runs_total", labels={"repo": repo, "result": result}
    )


def test_a_pass_that_runs_out_of_time_stops_and_the_next_pass_does_the_rest(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pass keeps each stored file, records no head and no success for the unfinished
    repository, and gives each later repository its cheap part: the visibility and the check of
    the head. A repository that did not change is a success, and one that changed waits with no
    file read. The log level stays that of the command, which drops each INFO record."""
    successes: list[str] = []

    def record(instrument: Instrument, _value: float, labels: dict[str, str]) -> None:
        if instrument is RAG_INGEST_LAST_SUCCESS_TIMESTAMP:
            successes.append(labels["repo"])

    passes = _Passes(
        tmp_path,
        {
            "owner/long": THREE_FILES,
            "owner/same": {"a.py": "def a(): pass\n"},
            "owner/new": {"b.py": "def b(): pass\n"},
        },
    )
    with time_machine.travel(NOW, tick=False) as clock:
        passes.run(FixedVectorEngine(), only=["owner/same"])
        assert passes.files("owner/same", "visibility") == {"public"}
        before = {repo: _runs(repo, "deadline") for repo in passes.urls}
        monkeypatch.setattr("devops_cli.ai.rag.ingest.emit", record)

        long, same, new = passes.run(_SlowEngine(clock), hours=0.5, private=("owner/same",))

        assert (long.success, long.stopped, long.files_left) == (False, True, 2)
        assert (same.success, same.skipped, same.stopped) == (True, True, False)
        assert (new.success, new.stopped, new.files_left) == (False, True, None)
        assert len(passes.files("owner/long")) == 1
        assert passes.files("owner/new") == set()
        assert passes.files("owner/same", "visibility") == {"private"}
        assert successes == ["owner/same"]
        assert passes.state("owner/long") == {}
        assert {r: _runs(r, "deadline") - n for r, n in before.items()} == {
            "owner/long": 1,
            "owner/same": 0,
            "owner/new": 1,
        }
        assert "Repository 'owner/long' stopped" in caplog.text
        assert "files left: 2" in caplog.text

        rest = FixedVectorEngine()
        results = passes.run(rest)

    assert [r.success for r in results] == [True, True, True]
    assert rest.call_count == 5
    assert passes.files("owner/long") == set(THREE_FILES)
    assert passes.state("owner/long")["head"] == results[0].head


def test_a_batch_that_failed_before_the_stop_still_fails_the_run(tmp_path: Path) -> None:
    """The end of the time hides no failure: the run names the file that it could not index."""
    for name, text in THREE_FILES.items():
        (tmp_path / "tree").mkdir(exist_ok=True)
        (tmp_path / "tree" / name).write_text(text, encoding="utf-8")
    passes = _Passes(tmp_path, {})
    with time_machine.travel(NOW, tick=False) as clock:
        indexer = passes.indexer(_SlowEngine(clock, refused="def f1"), tmp_path / "rag")
        with pytest.raises(EmbeddingsError, match=r"f1\.py"):
            indexer.index_workspace(
                tmp_path / "tree",
                project="owner/repo",
                visibility="public",
                stop_at=NOW + timedelta(hours=1.5),
            )

    assert passes.files("owner/repo") == {"f0.py"}


@pytest.mark.parametrize(
    ("deadline", "expected"),
    [
        (None, None),
        ("0001-01-01T00:00:00Z", None),
        ("2026-12-26T14:00:00Z", timedelta(minutes=108)),
        ("2026-12-26T12:08:00Z", timedelta(minutes=7, seconds=12)),
    ],
)
def test_a_pass_ends_before_the_deadline_that_argo_gives_its_pod(
    monkeypatch: pytest.MonkeyPatch, deadline: str | None, expected: timedelta | None
) -> None:
    """A tenth of the time stays for the batch in work and the later repositories, also in a retry,
    which has less time. Outside Argo, and with no deadline (its zero time), a pass has no end."""
    monkeypatch.delenv("ARGO_DEADLINE", raising=False)
    if deadline is not None:
        monkeypatch.setenv("ARGO_DEADLINE", deadline)

    with time_machine.travel(NOW, tick=False):
        end = pass_end()

    assert end == (None if expected is None else NOW + expected)


def test_the_command_gives_the_pass_its_end_and_exits_0_after_a_stop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stop is no failure of the Workflow, and the table names the count of files that are left."""
    monkeypatch.setenv("ARGO_DEADLINE", "2026-12-26T14:00:00Z")
    ends: list[datetime | None] = []

    def fake_pass(*, repo_filter: Any, stop_at: datetime | None) -> list[IngestResult]:
        ends.append(stop_at)
        return [
            IngestResult("owner/a", "1" * 8, "main", "public", False, stopped=True, files_left=2)
        ]

    monkeypatch.setattr("devops_cli.ai.rag.ingest.run_ingest_pass", fake_pass)
    with time_machine.travel(NOW, tick=False):
        result = CliRunner().invoke(app, ["ingest"])

    assert result.exit_code == 0
    assert ends == [NOW + timedelta(minutes=108)]
    assert "files left: 2" in result.output
