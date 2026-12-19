"""Tests for `devops ai chat-eval` persona lens evaluation (#5818)."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.exceptions.validation import ValidationError
from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.live("git")


def test_chat_eval_check_corpus_prints_item_ids_and_fact_counts(
    cli: Callable[..., Any],
) -> None:
    """`devops ai chat-eval --check-corpus` validates packaged items and prints id + fact count."""
    result = cli("ai", "chat-eval", "--check-corpus")
    assert result.exit_code == 0, result.stdout + result.stderr

    from devops_cli.ai.personas.chat_eval import load_chat_eval_corpus

    manifest = load_chat_eval_corpus()
    assert len(manifest.items) >= 15
    for item in manifest.items:
        assert item.id in result.stdout
        assert str(len(item.expected_facts)) in result.stdout


@pytest.mark.parametrize(
    ("bad_item", "missing_field"),
    [
        ({"id": "item-no-facts", "prompt": "What is X?"}, "expected_facts"),
        (
            {"id": "item-empty-facts", "prompt": "What is X?", "expected_facts": []},
            "expected_facts",
        ),
        ({"id": "item-no-prompt", "expected_facts": ["fact"]}, "prompt"),
    ],
)
def test_chat_eval_corpus_loader_rejects_invalid_item(
    tmp_path: Path, bad_item: dict[str, Any], missing_field: str
) -> None:
    """Corpus loader refuses an item lacking a required field and names both item and field."""
    from devops_cli.ai.personas.chat_eval import load_chat_eval_corpus

    manifest_path = tmp_path / "corpus.json"
    manifest_path.write_text(
        json.dumps({"threshold": 0.1, "items": [bad_item]}),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match=missing_field) as raised:
        load_chat_eval_corpus(manifest_path)

    assert bad_item["id"] in str(raised.value)


def test_chat_eval_runs_two_arms_without_judge_and_records_run_store(
    tmp_path: Path,
    cli: Callable[..., Any],
    model_fake: ModelFake,
) -> None:
    """`devops ai chat-eval --corpus` calls model once per item/arm and saves a RunRecord."""
    from devops_cli.ai.run_store import Mechanism, load_runs

    corpus_path = tmp_path / "corpus.json"
    corpus_path.write_text(
        json.dumps(
            {
                "threshold": 0.1,
                "items": [
                    {
                        "id": "k8s-secrets",
                        "prompt": "Where should secrets stay?",
                        "paths": ["k8s/devops/deploy.yaml"],
                        "expected_facts": ["never commit secrets", "Secret"],
                    },
                    {
                        "id": "qa-fakes",
                        "prompt": "Where should test doubles sit?",
                        "paths": ["tests/test_sample.py"],
                        "expected_facts": ["process edge", "ADR 9007"],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    # Per-item deterministic order: (generic, lens) for item 1, then (generic, lens) for item 2.
    model_fake.answer(
        "Generic reply without specific facts.",
        "Security guide: never commit secrets; use a Kubernetes Secret.",
        "Generic reply without specific facts.",
        "QA guide: test doubles belong at the process edge per ADR 9007.",
    )

    result = cli("ai", "chat-eval", "--corpus", str(corpus_path), "--json")
    assert result.exit_code == 0, result.stdout + result.stderr

    # 2 items * 2 arms = 4 calls, zero model judge calls.
    assert model_fake.call_count == 4
    assert model_fake.calls[0].system_prompt != model_fake.calls[1].system_prompt

    payload = json.loads(result.stdout)
    assert payload["generic_pass_rate"] == 0.0
    assert payload["lens_pass_rate"] == 1.0
    assert payload["improves"] is True

    runs = load_runs(Mechanism.CHAT_EVAL)
    assert len(runs) == 1
    saved = runs[0]
    assert saved.subject["items"] == 2
    assert "corpus_digest" in saved.subject
    rows = saved.results["rows"]
    assert len(rows) == 4
    lens_rows = {row["item_id"]: row for row in rows if row["arm"] == "lens"}
    generic_rows = {row["item_id"]: row for row in rows if row["arm"] == "generic"}
    assert lens_rows["k8s-secrets"]["lens"] == "devsecops"
    assert lens_rows["k8s-secrets"]["rule_id"] == "path.k8s"
    assert lens_rows["k8s-secrets"]["passed"] is True
    assert generic_rows["k8s-secrets"]["lens"] == "none"
    assert generic_rows["k8s-secrets"]["rule_id"] == ""
    assert generic_rows["k8s-secrets"]["passed"] is False
    for row in rows:
        assert len(row["chat_prompt_digest"]) == 16


def test_chat_prompt_digest_tracks_persona_edit_and_ignores_review_prompt(
    tmp_path: Path,
) -> None:
    """Editing architect/role.md updates lens digest; editing review_group_analysis.md does not."""
    from devops_cli.ai import personas as personas_pkg
    from devops_cli.ai.personas import (
        PERSONAS,
        Persona,
        chat_prompt_digest,
        generic_chat_prompt,
    )
    from devops_cli.ai.personas.chat_eval import compute_arm_prompt_and_digest
    from devops_cli.ai.personas.lens import LensChoice

    src_personas = Path(personas_pkg.__file__).parent
    src_tasks = src_personas.parent / "tasks"
    tmp_personas = tmp_path / "personas"
    tmp_tasks = tmp_path / "tasks"
    shutil.copytree(src_personas, tmp_personas)
    shutil.copytree(src_tasks, tmp_tasks)

    choice = LensChoice(lens=Persona.ARCHITECT, rule_id="path.src", source="rule")
    baseline_lens_prompt, baseline_lens_digest = compute_arm_prompt_and_digest(
        choice, personas_dir=tmp_personas, tasks_dir=tmp_tasks
    )
    _, baseline_generic_digest = compute_arm_prompt_and_digest(
        None, personas_dir=tmp_personas, tasks_dir=tmp_tasks
    )

    assert baseline_lens_digest == chat_prompt_digest(baseline_lens_prompt)
    assert baseline_generic_digest == chat_prompt_digest(generic_chat_prompt(tasks_dir=tmp_tasks))
    assert baseline_lens_digest != baseline_generic_digest
    assert chat_prompt_digest(PERSONAS[Persona.ARCHITECT].chat_prompt) == baseline_lens_digest

    # Edit review_group_analysis.md -> neither chat digest changes.
    review_prompt = tmp_tasks / "review_group_analysis.md"
    review_prompt.write_text(review_prompt.read_text(encoding="utf-8") + "\n# extra\n", "utf-8")
    _, after_review_lens = compute_arm_prompt_and_digest(
        choice, personas_dir=tmp_personas, tasks_dir=tmp_tasks
    )
    _, after_review_generic = compute_arm_prompt_and_digest(
        None, personas_dir=tmp_personas, tasks_dir=tmp_tasks
    )
    assert after_review_lens == baseline_lens_digest
    assert after_review_generic == baseline_generic_digest

    # Edit architect/role.md -> lens digest changes, generic stays unchanged.
    arch_role = tmp_personas / "architect" / "role.md"
    arch_role.write_text(arch_role.read_text(encoding="utf-8") + "\nExtra rule.\n", "utf-8")
    _, after_role_lens = compute_arm_prompt_and_digest(
        choice, personas_dir=tmp_personas, tasks_dir=tmp_tasks
    )
    _, after_role_generic = compute_arm_prompt_and_digest(
        None, personas_dir=tmp_personas, tasks_dir=tmp_tasks
    )
    assert after_role_lens != baseline_lens_digest
    assert after_role_generic == baseline_generic_digest


def test_chat_eval_threshold_strict_greater_than_boundary() -> None:
    """Improvement requires lens pass rate minus generic pass rate strictly above threshold."""
    from devops_cli.ai.personas.chat_eval import score_threshold_verdict

    at_threshold = score_threshold_verdict(
        lens_pass_rate=0.75, generic_pass_rate=0.50, threshold=0.25
    )
    assert at_threshold.improves is False
    assert "0.25" in at_threshold.summary

    above_threshold = score_threshold_verdict(
        lens_pass_rate=1.00, generic_pass_rate=0.50, threshold=0.25
    )
    assert above_threshold.improves is True
    assert "0.25" in above_threshold.summary


def test_chat_command_keeps_architect_as_omitted_default_persona() -> None:
    """`devops ai chat` keeps `architect` as its resolved omitted persona default (#5818)."""
    from devops_cli.ai.personas import Persona
    from devops_cli.commands.ai import resolve_chat_lens

    resolved, choice = resolve_chat_lens(None)
    assert resolved is Persona.ARCHITECT
    assert choice.source == "default"


def test_chat_eval_cli_table_and_json_dry_run_modes(
    tmp_path: Path,
    cli: Callable[..., Any],
    model_fake: ModelFake,
) -> None:
    """Cover `--check-corpus --json`, `--dry-run --json`, `--model`, and table output."""
    corpus_path = tmp_path / "mini.json"
    corpus_path.write_text(
        json.dumps(
            {
                "threshold": 0.1,
                "items": [
                    {
                        "id": "mini-1",
                        "prompt": "Where do secrets go?",
                        "paths": ["k8s/devops/app.yaml"],
                        "expected_facts": ["Secret"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    check_json = cli("ai", "chat-eval", "--corpus", str(corpus_path), "--check-corpus", "--json")
    assert check_json.exit_code == 0, check_json.stdout + check_json.stderr
    assert json.loads(check_json.stdout)["items"] == [{"id": "mini-1", "expected_facts": 1}]

    dry_json = cli("ai", "chat-eval", "--corpus", str(corpus_path), "--dry-run", "--json")
    assert dry_json.exit_code == 0, dry_json.stdout + dry_json.stderr
    assert json.loads(dry_json.stdout)["dry_run"] is True

    dry_table = cli("ai", "chat-eval", "--corpus", str(corpus_path), "--dry-run", "--model", "demo")
    assert dry_table.exit_code == 0, dry_table.stdout + dry_table.stderr

    model_fake.answer("No secret mention.", "Use a Kubernetes Secret.")
    table_res = cli("ai", "chat-eval", "--corpus", str(corpus_path), "--model", "demo")
    assert table_res.exit_code == 0, table_res.stdout + table_res.stderr
    assert "Lens pass rate" in table_res.stdout


def test_chat_eval_corpus_loader_rejects_bad_manifest_shapes(tmp_path: Path) -> None:
    """Reject missing threshold, non-object JSON, duplicate ids, and empty fact entries."""
    from devops_cli.ai.personas.chat_eval import load_chat_eval_corpus

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValidationError, match="Could not read corpus"):
        load_chat_eval_corpus(bad_json)

    no_threshold = tmp_path / "nothresh.json"
    no_threshold.write_text(json.dumps({"items": []}), encoding="utf-8")
    with pytest.raises(ValidationError, match="threshold"):
        load_chat_eval_corpus(no_threshold)

    empty_fact = tmp_path / "empty_fact.json"
    empty_fact.write_text(
        json.dumps(
            {
                "threshold": 0.1,
                "items": [{"id": "a", "prompt": "p", "expected_facts": ["  "]}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="expected_facts"):
        load_chat_eval_corpus(empty_fact)

    dup = tmp_path / "dup.json"
    dup.write_text(
        json.dumps(
            {
                "threshold": 0.1,
                "items": [
                    {"id": "dup-id", "prompt": "p1", "expected_facts": ["f1"]},
                    {"id": "dup-id", "prompt": "p2", "expected_facts": ["f2"]},
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="Duplicate"):
        load_chat_eval_corpus(dup)
