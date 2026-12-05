# Proposal: #8283

## Why

`devops roadmap resolve` (#4808) requires a passing stored gold-set score before any live run starts, but no gold set fixture (`tests/fixtures/roadmap_eval/resolve/gold_answers.json`), gold-set scorer (`devops roadmap eval resolve`), or registered `resolve.question_class` decision point exists yet. Meanwhile `#8254` and `AGENTS.md` moved host and repository settings to agent steps, so the gold set must be rebuilt from real item bodies under the 2026-12-03 rules (`rules_date: "2026-12-03"`), and `classify_question` currently misclassifies spend-approval questions (`#3566`, `#3239`, `#3066`, `#3291`) as `ANSWERABLE`.

## What Changes

- Rebuild and commit `tests/fixtures/roadmap_eval/resolve/gold_answers.json` (`rules_date: "2026-12-03"`, no `evidence` key) with 58 real `ANSWERABLE` (`K_TOOL`, `K_REC`, `K_DOC`, `K_BP`) cases verified against `base_commit`, 19 real `P_STEP` cases, and 10 real `OWNER` cases.
- Widen the `spend caps` owner pattern in `src/devops_cli/roadmap/resolve.py` so `classify_question` classifies approvals of spend, paid runs, or cost rises (`#3566`, `#3239`, `#3066`, `#3291`) as `OWNER`.
- Add `src/devops_cli/roadmap/resolve_eval.py` (pydantic-evals dataset scorer, `base_commit` source gate check, cuts fitter, and `gold_score.json` writer) and register `devops roadmap eval resolve` (`src/devops_cli/commands/roadmap_eval_resolve.py`, `src/devops_cli/commands/roadmap_eval.py`) plus help/message catalog entries and regenerated CLI docs.
- Add registered decision point `resolve.question_class` (`src/devops_cli/roadmap/resolve_question_class.py`, `question_class_cuts.json`), wire it into `decision_registry.py`, `decision_table.py`, `docs/roadmap/decision-points.md`, and `resolve_answer.py` / `roadmap_jobs.py` so `shadow` mode records a band while leaving answers unchanged.

## Capabilities

- `roadmap-resolve`: modified and extended.
- `decision-workflows`: extended with `resolve.question_class` registration and fitted cuts.

## Impact

- Commands: adds `devops roadmap eval resolve` (`--replay`, `--dry-run`, `--write-cuts`, `--source`); regenerates CLI docs (`uv run devops docs generate`).
- Decision points: registers `resolve.question_class` in `REGISTRY` and `POINT_CUTS` (38 total series across 4 points, within the 92-series bound).
- Post-merge person step: after merge, owner sets `roadmap.decisions.resolve.question_class` to `shadow` and an agent runs the 5-item live proof after release.

## Feasibility

- Checked against repository HEAD: `resolve_measure.py` already defines `GoldScore`, `gold_score_path()`, and `gold_gate_problem()`, while `decision_registry.py` / `decision_table.py` only hold `alternatives.reply_fixable`, `brain.reference_relevance`, and `premise.verdict`.
- Real item bodies and comments hold all 58 sourced `Key questions` / verified `path:line` quotes, 19 `Pending a person` cases, and 10 `OWNER` cases (verified with `classify_question` confirming the 4 spend texts previously returned `ANSWERABLE`).

## Existing Tool Considered

The alternatives check in `#8283` records verdict `in-use` for `pydantic-evals` (`https://pypi.org/project/pydantic-evals`, MIT). It provides `Dataset`, `Case`, evaluators, class confusion counts, and recorded-reply replay for the scorer, leaving the gold fixture, `git show` `base_commit` source verification, `resolve.question_class` point definition, and cuts fitting via existing `decision_fit.fit_cuts` to repository code.
