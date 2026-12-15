# Change: Replace file-read proofs in living specs

Issue: #7564

## Why

Living specs under `openspec/specs/` still asked tests to read documents, prompts, skills, workflows, manifests, config files, and dashboards directly (including passive `is read` scenarios, `ci-*` specs left behind by #8042 and #6083, and a requirement referencing the deleted prompt `roadmap_stage_change.md`). Refine and stage jobs copy living spec forms, so file-reading test proofs kept reappearing contrary to #7243 and `openspec/config.yaml`.

## What Changes

- Replace in-scope document, prompt, skill, workflow, manifest, config, and dashboard file-read scenarios across 45 living spec capabilities with pre-commit hook command proofs (`docs-check`, `actionlint`, `zizmor`, `kubeconform`, `argo-lint`, `check-jsonschema`, `bandit-src`, `bandit-tests`, `osv-scanner`) or `devops` command proofs.
- Remove living spec requirements that only restated document/prompt prose or named the deleted prompt `roadmap_stage_change.md`.
- Remove the sentence-reader tests named by the removed requirements (`tests/invariants/test_self_improvement_study_line.py`, `test_the_prompt_requires_a_read_before_a_lack`, `test_the_person_kind_holds_no_agent_step_and_a_decision_compares_2_options`, and `test_refine_reply_separates_dated_text_from_live_state`).

## Impact

- Affected specs: 45 living specs under `openspec/specs/` updated via `MODIFIED` and `REMOVED` deltas.
- Affected tests: removed sentence-reader tests in `tests/invariants/test_self_improvement_study_line.py`, `tests/roadmap/test_roadmap_alternatives.py`, and `tests/roadmap/refine/test_roadmap_refine_proposal.py`.
- No runtime `src/` code changes.
