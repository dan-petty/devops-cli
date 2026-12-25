"""Roadmap model-tier trials: settings, stable share routing, and shadow recording (#5177)."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

import pytest
from pydantic_ai.models.decision import NoulQuestion

if TYPE_CHECKING:
    from pathlib import Path

from devops_cli.ai.client.factory import get_task_model
from devops_cli.config.constants import CONST_AI_JEV_MODEL
from devops_cli.config.settings import Settings, TrialMode
from devops_cli.roadmap.decision_point import Band, DecisionPoint, Mode, ResolverChain
from devops_cli.roadmap.job_result import (
    RoadmapJob,
    attempt_context,
    log_job_result,
)
from tests.support.fakes.jev import JevFake


def test_settings_load_model_trials_and_default_empty() -> None:
    """`roadmap.model_trials` defaults to empty and parses trial definitions (#5177)."""
    default = Settings()
    assert default.roadmap.model_trials == []

    configured = Settings(
        roadmap={
            "model_trials": [
                {
                    "task": "stage",
                    "candidate": "ollama/qwen3.8:27b",
                    "mode": "share",
                    "share": 0.2,
                }
            ]
        }
    )
    assert len(configured.roadmap.model_trials) == 1
    trial = configured.roadmap.model_trials[0]
    assert (trial.mode, trial.share) == (TrialMode.SHARE, 0.2)


def test_share_routing_is_stable_and_matches_configured_share() -> None:
    """`get_task_model` sends ~20% of 1,000 items to the candidate and matches across runs (#5177)."""
    settings = Settings(
        ai={
            "model": "qwen3:8b",
            "ollama_urls": ["http://ollama.example.invalid:11434"],
        },
        roadmap={
            "model_trials": [
                {
                    "task": "stage",
                    "candidate": "qwen3.8:27b",
                    "mode": "share",
                    "share": 0.2,
                }
            ]
        },
    )

    items = list(range(1, 1001))
    first_pass = [get_task_model("stage", settings=settings, item=n).model_name for n in items]
    second_pass = [get_task_model("stage", settings=settings, item=n).model_name for n in items]

    candidate_count = sum(1 for name in first_pass if name == "qwen3.8:27b")
    assert 150 <= candidate_count <= 250
    assert first_pass == second_pass


def test_share_trial_writes_result_line_and_leaves_settings_unchanged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A routed attempt logs `trial=<name>` and `model=<candidate>` and mutates no setting (#5177)."""
    settings = Settings(
        ai={
            "model": "qwen3:8b",
            "ollama_urls": ["http://ollama.example.invalid:11434"],
        },
        roadmap={
            "model_trials": [
                {
                    "name": "stage-local-qwen",
                    "task": "stage",
                    "candidate": "qwen3.8:27b",
                    "mode": "share",
                    "share": 0.2,
                }
            ]
        },
    )
    cand_item = next(
        n
        for n in range(1, 200)
        if get_task_model("stage", settings=settings, item=n).model_name == "qwen3.8:27b"
    )

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        with attempt_context():
            model = get_task_model("stage", settings=settings, item=cand_item)
            assert model.model_name == "qwen3.8:27b"
            log_job_result(RoadmapJob.STAGE, "example/repo", cand_item, "staged")

    assert settings.ai.for_task("stage").model == "qwen3:8b"
    result_lines = [
        r.getMessage() for r in caplog.records if "roadmap job result:" in r.getMessage()
    ]
    assert len(result_lines) == 1
    assert "trial=stage-local-qwen" in result_lines[0]
    assert "model=qwen3.8:27b" in result_lines[0]


def test_shadow_trial_at_decision_point_records_both_and_applies_current(
    tmp_path: Path,
    jev: JevFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """In `shadow` mode a decision point queries the candidate, logs both bands, and applies current (#5177)."""
    cuts = tmp_path / "cuts.json"
    cuts.write_text(
        json.dumps(
            {
                "step": "stage.test_shadow",
                "model": CONST_AI_JEV_MODEL,
                "fitted": "2026-12-01",
                "cases": 40,
                "cuts": {"q": {"continue_below": 0.3, "flag_at": 0.8}},
                "report": {"other_half": {"skip_rate": 0.1}},
            }
        ),
        encoding="utf-8",
    )
    point: DecisionPoint[dict[str, Any]] = DecisionPoint(
        name="alternatives.reply_fixable",
        questions={"q": NoulQuestion(instructions="Should it run?")},
        evidence=lambda s: dict(s),
        bands={Band.CONTINUE: "skip", Band.REVIEW: "review", Band.FLAG: "flag"},
        cuts=cuts,
    )
    settings = Settings(
        ai={"decision_model": CONST_AI_JEV_MODEL},
        roadmap={
            "model_trials": [
                {
                    "name": "jev-shadow",
                    "task": "decision_model",
                    "candidate": "typesafe/jev-2.0",
                    "mode": "shadow",
                    "share": 1.0,
                }
            ],
        },
    )

    jev.picks = {"q": 0.9}
    candidate_jev = JevFake()
    candidate_jev.answered = "typesafe/jev-2.0"
    candidate_jev.picks = {"q": 0.1}

    chain = ResolverChain(
        point,
        Mode.ON,
        model_name=CONST_AI_JEV_MODEL,
        model=jev.model,
        candidate_model=candidate_jev.model,
        settings=settings,
    )
    with caplog.at_level(logging.INFO):
        record = chain.decide({"count": 3}, subject=42)

    assert record.band is Band.FLAG
    assert record.candidate_band is Band.CONTINUE
    assert record.trial == "jev-shadow"
    assert len(candidate_jev.requests) == 1
    decision_lines = [
        r.getMessage() for r in caplog.records if r.getMessage().startswith("decision ")
    ]
    assert any(
        '"band":"flag"' in line and '"candidate_band":"continue"' in line for line in decision_lines
    )


def test_roadmap_config_parses_and_rejects_model_trials_json() -> None:
    """`roadmap.model_trials` parses JSON strings, treats blank as empty, and rejects non-lists (#5177)."""
    empty_cfg = Settings(roadmap={"model_trials": "   "})
    assert empty_cfg.roadmap.model_trials == []

    parsed_cfg = Settings(
        roadmap={
            "model_trials": json.dumps(
                [
                    {
                        "name": "t1",
                        "task": "stage",
                        "candidate": "qwen3.8:27b",
                        "mode": "shadow",
                    }
                ]
            )
        }
    )
    assert len(parsed_cfg.roadmap.model_trials) == 1
    assert parsed_cfg.roadmap.model_trials[0].name == "t1"

    with pytest.raises(ValueError, match="must be a JSON list"):
        Settings(roadmap={"model_trials": "{bad json"})

    with pytest.raises(ValueError, match="list of trial objects"):
        Settings(roadmap={"model_trials": '{"name": "not-a-list"}'})


@pytest.mark.asyncio
async def test_shadow_candidate_handles_async_and_scoring_errors(
    tmp_path: Path, jev: JevFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Async shadow trial records candidate bands and tolerates candidate/scoring failures (#5177)."""
    import devops_cli.roadmap.decision_point as dp_mod

    cuts = tmp_path / "cuts.json"
    cuts.write_text(
        json.dumps(
            {
                "step": "stage.test_shadow_async",
                "model": CONST_AI_JEV_MODEL,
                "fitted": "2026-12-01",
                "cases": 40,
                "cuts": {"q": {"continue_below": 0.3, "flag_at": 0.8}},
                "report": {"other_half": {"skip_rate": 0.1}},
            }
        ),
        encoding="utf-8",
    )
    point: DecisionPoint[dict[str, Any]] = DecisionPoint(
        name="alternatives.reply_fixable",
        questions={"q": NoulQuestion(instructions="Should it run?")},
        evidence=lambda s: dict(s),
        bands={Band.CONTINUE: "skip", Band.REVIEW: "review", Band.FLAG: "flag"},
        cuts=cuts,
    )
    settings = Settings(
        ai={"decision_model": CONST_AI_JEV_MODEL},
        roadmap={
            "model_trials": [
                {
                    "name": "jev-shadow-async",
                    "task": "decision_model",
                    "candidate": "typesafe/jev-2.0",
                    "mode": "shadow",
                    "share": 1.0,
                }
            ],
        },
    )
    jev.picks = {"q": 0.9}
    cand = JevFake()
    cand.answered = "typesafe/jev-2.0"
    cand.picks = {"q": 0.1}

    with attempt_context() as ctx:
        chain = ResolverChain(
            point,
            Mode.ON,
            model_name=CONST_AI_JEV_MODEL,
            model=jev.model,
            candidate_model=cand.model,
            settings=settings,
        )
        record = await chain.adecide({"count": 3}, subject=11)
        assert record.candidate_band is Band.CONTINUE
        names = ctx.names()
        assert names["trial"] == "jev-shadow-async"
        assert names["current_band"] == "flag"
        assert names["candidate_band"] == "continue"

    real_adecide = dp_mod.adecide

    async def _fail_cand_adecide(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("model_name") == "typesafe/jev-2.0":
            raise TimeoutError("candidate timed out")
        return await real_adecide(*args, **kwargs)

    monkeypatch.setattr(dp_mod, "adecide", _fail_cand_adecide)
    record_async_err = await chain.adecide({"count": 3}, subject=13)
    assert record_async_err.band is Band.FLAG
    assert record_async_err.candidate_band is None


def test_shadow_candidate_handles_sync_and_scoring_errors(
    tmp_path: Path, jev: JevFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sync shadow trial tolerates candidate request failures and candidate scoring errors (#5177)."""
    import devops_cli.roadmap.decision_point as dp_mod

    cuts = tmp_path / "cuts.json"
    cuts.write_text(
        json.dumps(
            {
                "step": "stage.test_shadow_sync",
                "model": CONST_AI_JEV_MODEL,
                "fitted": "2026-12-01",
                "cases": 40,
                "cuts": {"q": {"continue_below": 0.3, "flag_at": 0.8}},
                "report": {"other_half": {"skip_rate": 0.1}},
            }
        ),
        encoding="utf-8",
    )
    point: DecisionPoint[dict[str, Any]] = DecisionPoint(
        name="alternatives.reply_fixable",
        questions={"q": NoulQuestion(instructions="Should it run?")},
        evidence=lambda s: dict(s),
        bands={Band.CONTINUE: "skip", Band.REVIEW: "review", Band.FLAG: "flag"},
        cuts=cuts,
    )
    settings = Settings(
        ai={"decision_model": CONST_AI_JEV_MODEL},
        roadmap={
            "model_trials": [
                {
                    "name": "jev-shadow-sync",
                    "task": "decision_model",
                    "candidate": "typesafe/jev-2.0",
                    "mode": "shadow",
                    "share": 1.0,
                }
            ],
        },
    )
    jev.picks = {"q": 0.9}
    cand = JevFake()
    cand.answered = "typesafe/jev-2.0"
    cand.picks = {"q": 0.1}
    chain = ResolverChain(
        point,
        Mode.ON,
        model_name=CONST_AI_JEV_MODEL,
        model=jev.model,
        candidate_model=cand.model,
        settings=settings,
    )

    real_decide = dp_mod.decide

    def _fail_cand_decide(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("model_name") == "typesafe/jev-2.0":
            raise TimeoutError("candidate timed out")
        return real_decide(*args, **kwargs)

    monkeypatch.setattr(dp_mod, "decide", _fail_cand_decide)
    record_sync_err = chain.decide({"count": 3}, subject=12)
    assert record_sync_err.band is Band.FLAG
    assert record_sync_err.candidate_band is None

    real_probs = dp_mod.probabilities_of
    prob_calls = 0

    def _fail_second_probs(resp: Any) -> dict[str, float]:
        nonlocal prob_calls
        prob_calls += 1
        if prob_calls == 2:
            raise ValueError("bad probs")
        return real_probs(resp)

    monkeypatch.setattr(dp_mod, "decide", real_decide)
    monkeypatch.setattr(dp_mod, "probabilities_of", _fail_second_probs)
    record_bad_prob = chain.decide({"count": 3}, subject=14)
    assert record_bad_prob.band is Band.FLAG
    assert record_bad_prob.candidate_band is None
