# Decision points catalogue

This catalogue lists every named decision point in the roadmap workflows (`src/devops_cli/roadmap/decision_registry.py`, [ADR 0044](../adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md)). Each point sets its **bar** before the fit runs. Bars come from data limits or the oracle, never guesses, and fitted cuts live in the JSON file of each point rather than in source constants.

## Registered decision points

### `alternatives.reply_fixable`

- **Resolver chain.** `rule`, `fallback` (`asks_model: False`).
- **Questions.** None (deterministic refusal-code classifier in `src/devops_cli/roadmap/alternatives_reply_fixable.py`).
- **Evidence.** Counts only (`code` and `earlier_code`).
- **Cuts file.** `src/devops_cli/roadmap/alternatives_cuts.json`.
- **Bands.** `continue` keeps the 3-day retry wait; `review` returns a fixable refused reply once; `flag` marks flagged refusals.
- **Mode now.** `rule`.
- **Bar.** Deterministic schema-code check proven on recorded refused alternatives replies (`#4864`), needing no model resolver.

### `brain.reference_relevance`

- **Resolver chain.** `model`, `fallback` (runs only on public repositories; private repositories skip per ADR 0023 section 7).
- **Questions.** Single `Noul` question `off_need` (`src/devops_cli/roadmap/references/relevance.py`).
- **Evidence.** Length-capped item need, candidate path, description, license, and matched symbols.
- **Cuts file.** `src/devops_cli/roadmap/references/reference_relevance_cuts.json`.
- **Bands.** `continue` links the candidate; `review` omits it; `flag` omits it and logs the case.
- **Mode now.** `shadow`.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks) before enabling `on` (`#4672`, `#4847`).

### `brain.merge_same_need`

- **Resolver chain.** `model`, `fallback` (`shadow` mode until fitted).
- **Questions.** Single `Noul` question `same_need` (`src/devops_cli/roadmap/brain_merge.py`).
- **Evidence.** Length-capped pair titles, need lines, canonical `tool_id`, and member overlap ratio.
- **Cuts file.** `src/devops_cli/roadmap/brain_merge_same_need_cuts.json`.
- **Bands.** `continue` keeps entries apart; `review` forwards to consolidate judge; `flag` forwards and logs.
- **Mode now.** `shadow`.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks) before enabling `on` (`#4687`, `#4847`).

### `brain.entry_quality`

- **Resolver chain.** `model`, `fallback` (`shadow` mode until fitted).
- **Questions.** Single `Score` question `quality_risk` (`src/devops_cli/roadmap/brain_quality.py`).
- **Evidence.** Entry id, age in days, source open flag, usage count, support count, and ADR status.
- **Cuts file.** `src/devops_cli/roadmap/brain_entry_quality_cuts.json`.
- **Bands.** `continue` keeps deterministic score outcome; `review` flags for weekly improve; `flag` flags and logs.
- **Mode now.** `shadow`.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks) before enabling `on` (`#4687`, `#4847`).

## Planned decision points

| Point | Proposed chain | Bar before data / prerequisites |
| :--- | :--- | :--- |
| `intake.proposal` | `rule`, `model`, `fallback` | At least 100 closed shadow items where Jev matches the triage model on the field with zero false duplicate flags. |
| `stage.explore_stop` | `rule` / `model`, `fallback` | Offline: >= 90% settled checkpoints on held-out half cutting >= 20% calls; Live: >= 40 `on` runs with lower median calls and no rise in plan refusals. |
| `stage.tier_route` | `rule`, `model`, `fallback` | At least 100 runs with >= 15% per-merged-item cost reduction and no increase in stops (`#4284`). |
| `resolve.question_class` | `model`, `fallback` | At least 30 questions in `continue` with zero misclassified `OWNER` questions (< 10% loss at 95% confidence). |
| `defect.route` | Undecided | Deferred until defect inventory establishes an ambiguity that deterministic rules cannot classify. |
