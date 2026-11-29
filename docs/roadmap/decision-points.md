# Decision points catalogue

This catalogue lists every named decision point in the roadmap workflows (`src/devops_cli/roadmap/decision_registry.py`, [ADR 0044](../adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md)). Each point sets its **bar** before the fit runs. Bars come from data limits or the oracle, never guesses, and fitted cuts live in the JSON file of each point rather than in source constants.

## Registered decision points

### `stage.verify_screen`

- **Resolver chain.** `model`, `fallback`.
- **Questions.** Nine `Noul` questions (`missing_path`, `false_premise`, `spec_delta_wrong`, `verify_form`, `task_order`, `criterion_dropped`, `ignores_existing_code`, `contrived_test`, `other`) in `src/devops_cli/roadmap/stage/stage_jev_screen.py`.
- **Evidence.** Structured digest from `stage_jev_screen` (criteria, groups, missing repository paths, and verify-test coverage).
- **Cuts file.** `src/devops_cli/roadmap/stage/jev_screen_cuts.json`.
- **Bands.** `continue` skips the reviewer when `on`; `review` runs it; `flag` runs it and logs the flagged question.
- **Mode now.** `shadow`.
- **Bar for `on`.** At least 30 live reviews in band `continue` with zero open serious findings (blocker or major) and at least 10% share of all reviews (`rule of three`: under 10% loss at 95% confidence). A serious finding in band `continue` resets the count to zero and forces a refit.

### `alternatives.reply_fixable`

- **Resolver chain.** `rule`, `fallback` (`asks_model: False`).
- **Questions.** None (deterministic refusal-code classifier in `src/devops_cli/roadmap/alternatives_reply_fixable.py`).
- **Evidence.** Counts only (`code` and `earlier_code`).
- **Cuts file.** `src/devops_cli/roadmap/alternatives_cuts.json`.
- **Bands.** `continue` keeps the 3-day retry wait; `review` returns a fixable refused reply once; `flag` marks flagged refusals.
- **Mode now.** `rule`.
- **Bar.** Deterministic schema-code check proven on recorded refused alternatives replies (`#4864`), needing no model resolver.

### `implement.extension`

- **Resolver chain.** `rule`, `fallback` (`#7381` adds Jev in `shadow` beside the rule).
- **Questions.** Fixed `Noul` checkpoint question metadata in `src/devops_cli/roadmap/implement/implement_limits.py` (unused while `asks_model=False`).
- **Evidence.** Progress counts over the last 20 tool calls (`ProgressDigest`: edits and refused commands).
- **Cuts file.** `implement_extension_cuts.json` (unfitted, in the `implement` package; `FIT_BAR_POINTS` enforces the fit bar).
- **Bands.** `continue`, `review`, and `flag` govern one step-token extension up to `step_token_ceiling`.
- **Mode now.** `rule`.
- **Bar for `on`.** Zero errors across the 33 labelled checkpoints (`#4394`) for the rule; any model switch-on additionally requires passing `FIT_BAR_POINTS` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks in `decision_table.py`).

### `brain.reference_relevance`

- **Resolver chain.** `model`, `fallback` (runs only on public repositories; private repositories skip per ADR 0023 section 7).
- **Questions.** Single `Noul` question `off_need` (`src/devops_cli/roadmap/references/relevance.py`).
- **Evidence.** Length-capped item need, candidate path, description, license, and matched symbols.
- **Cuts file.** `src/devops_cli/roadmap/references/reference_relevance_cuts.json`.
- **Bands.** `continue` links the candidate; `review` omits it; `flag` omits it and logs the case.
- **Mode now.** `shadow`.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks) before enabling `on` (`#4672`, `#4847`).

## Planned decision points

| Point | Proposed chain | Bar before data / prerequisites |
| :--- | :--- | :--- |
| `intake.proposal` | `rule`, `model`, `fallback` | At least 100 closed shadow items where Jev matches the triage model on the field with zero false duplicate flags. |
| `stage_ready.completeness` | `model`, `fallback` | Requires rebuilt per-criterion digest (`#4317`); <= 10% false holds and >= 80% missing-criterion recall on >= 30 labelled cases (>= 10 per class). |
| `stage.explore_stop` | `rule` / `model`, `fallback` | Offline: >= 90% settled checkpoints on held-out half cutting >= 20% calls; Live: >= 40 `on` runs with lower median calls and no rise in plan refusals. |
| `stage.tier_route` | `rule`, `model`, `fallback` | At least 100 runs with >= 15% per-merged-item cost reduction and no increase in stops (`#4284`). |
| `resolve.question_class` | `model`, `fallback` | At least 30 questions in `continue` with zero misclassified `OWNER` questions (< 10% loss at 95% confidence). |
| `defect.route` | Undecided | Deferred until defect inventory establishes an ambiguity that deterministic rules cannot classify. |
