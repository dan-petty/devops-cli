"""`devops roadmap eval jev` (#4298): the Jev comparison lives in the `eval` group, and a dry run
or a run over the call limit makes no request. The scoring is tested in
`tests/roadmap/test_roadmap_jev_eval.py`."""

from __future__ import annotations

from typing import TYPE_CHECKING

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.duplicate_eval import load_cases
from devops_cli.roadmap.jev_eval import load_label_cases, planned_calls
from devops_cli.roadmap.stores.store import install_roadmap_store
from tests.support.roadmap_intake import REPO, Roadmap

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from typing import Any

    from tests.support.fakes.model import ModelFake

CALLS = planned_calls(len(load_cases()), len(load_label_cases()))


def test_the_eval_group_lists_the_jev_comparison(cli: Callable[..., Any]) -> None:
    result = cli("roadmap", "eval", "jev", "--help")
    assert (result.exit_code, "--max-calls" in result.output, "--dry-run" in result.output) == (
        0,
        True,
        True,
    )


def test_a_dry_run_names_the_calls_and_makes_no_model_call(
    cli: Callable[..., Any], model_fake: ModelFake
) -> None:
    result = cli("roadmap", "eval", "jev", "--dry-run")

    assert result.exit_code == 0
    assert f"{CALLS} call(s)" in " ".join(result.output.split())
    assert model_fake.call_count == 0


def test_a_run_that_needs_more_calls_than_the_limit_stops_before_the_first_call(
    cli: Callable[..., Any], model_fake: ModelFake
) -> None:
    result = cli("roadmap", "eval", "jev", "--max-calls", str(CALLS - 1))

    expected = MESSAGES.roadmap.jev_compare_over_limit.format(calls=CALLS, limit=CALLS - 1)
    assert (result.exit_code, expected in " ".join(result.output.split())) == (2, True)
    assert model_fake.call_count == 0


MARK = (
    '{"at":"2026-11-10T12:00:00Z","answers":{"priority":["P1-High",0.8,"P2-Medium"],'
    '"value":["High",0.7,"Medium"],"effort":["Low",0.9,"Low"]}}'
)


def test_from_shadow_prints_the_report_of_the_records_and_makes_no_model_call(
    cli: Callable[..., Any], model_fake: ModelFake
) -> None:
    from devops_cli.roadmap.stores.store import IntakeRecordKey

    roadmap = Roadmap()
    number = roadmap.issue("Cache embeddings")
    roadmap.store.set_marks(roadmap.item(number), {IntakeRecordKey.JEV_SHADOW: MARK})
    install_roadmap_store(lambda repo, **_: roadmap.store)

    result = cli("roadmap", "eval", "jev", "--from-shadow", "--repo", REPO)

    assert result.exit_code == 0
    text = " ".join(result.output.split())
    assert "1 issue(s)" in text
    assert "- priority: 1 record(s)" in text
    assert model_fake.call_count == 0


def test_from_shadow_with_no_record_says_how_to_start_one(cli: Callable[..., Any]) -> None:
    install_roadmap_store(lambda repo, **_: Roadmap().store)

    result = cli("roadmap", "eval", "jev", "--from-shadow", "--repo", REPO)

    assert (
        result.exit_code,
        "`intake.proposal` to `shadow`" in " ".join(result.output.split()),
    ) == (
        0,
        True,
    )


def test_from_shadow_with_dry_run_opens_no_store(cli: Callable[..., Any]) -> None:
    def refuse(repo: str, **_: object) -> object:
        raise AssertionError("opened a store")

    install_roadmap_store(refuse)  # type: ignore[arg-type]

    result = cli("roadmap", "eval", "jev", "--from-shadow", "--dry-run", "--repo", REPO)

    assert (result.exit_code, "no request was made" in " ".join(result.output.split())) == (0, True)


def _patch_small_eval(monkeypatch: Any) -> None:
    from devops_cli.roadmap import duplicate_eval, jev_eval

    monkeypatch.setattr(duplicate_eval, "load_cases", lambda: load_cases()[:1])
    monkeypatch.setattr(jev_eval, "load_label_cases", lambda: load_label_cases()[:1])


def test_completed_comparison_writes_score_record_and_preserves_history(
    cli: Callable[..., Any],
    model_fake: ModelFake,
    jev: Any,
    keyring_store: Any,
    monkeypatch: Any,
    config: Callable[..., Path],
) -> None:
    """Each completed `eval jev` run appends a record under `.data/` while keeping earlier runs."""
    from devops_cli.config.constants import CONST_AI_JEV_MODEL
    from devops_cli.roadmap.jev_eval import JevEvalScoreRecord, jev_eval_scores_path

    _ = (keyring_store, model_fake)
    jev.over_loopback()
    config(ai={"gateway_url": jev.url, "allow_private_network": True})
    _patch_small_eval(monkeypatch)

    first = cli("roadmap", "eval", "jev")
    assert first.exit_code == 0, first.output
    second = cli("roadmap", "eval", "jev")
    assert second.exit_code == 0, second.output

    store = jev_eval_scores_path()
    lines = [line for line in store.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 2
    for line in lines:
        rec = JevEvalScoreRecord.model_validate_json(line)
        assert rec.model == CONST_AI_JEV_MODEL
        assert 0.0 <= rec.score <= 1.0
        assert "T" in rec.date


def test_dry_run_and_from_shadow_write_no_score_record(
    cli: Callable[..., Any], monkeypatch: Any
) -> None:
    """Neither `--dry-run` nor `--from-shadow` appends a Jev score record."""
    from devops_cli.roadmap.jev_eval import jev_eval_scores_path

    _ = monkeypatch
    install_roadmap_store(lambda repo, **_: Roadmap().store)

    dry = cli("roadmap", "eval", "jev", "--dry-run")
    shadow = cli("roadmap", "eval", "jev", "--from-shadow", "--repo", REPO)
    assert (dry.exit_code, shadow.exit_code) == (0, 0)
    assert not jev_eval_scores_path().exists()


def test_failed_score_write_prints_comparison_error_and_exits_1(
    cli: Callable[..., Any],
    model_fake: ModelFake,
    jev: Any,
    keyring_store: Any,
    monkeypatch: Any,
    config: Callable[..., Path],
) -> None:
    """When appending the score record raises `OSError`, comparison prints, error prints, exit is 1."""
    from devops_cli.roadmap import jev_eval

    _ = (keyring_store, model_fake)
    jev.over_loopback()
    config(ai={"gateway_url": jev.url, "allow_private_network": True})
    _patch_small_eval(monkeypatch)

    def _fail_write(*_args: Any, **_kwargs: Any) -> Any:
        raise OSError("disk full")

    monkeypatch.setattr(jev_eval, "append_jev_eval_score", _fail_write)

    res = cli("roadmap", "eval", "jev")
    assert res.exit_code == 1
    assert "Jev" in res.output
    assert "disk full" in res.output
