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

- **Resolver chain.** `model`, `fallback` (runs only on public repositories; private repositories skip per ADR 0071 item 7).
- **Questions.** Single `Noul` question `off_need` (`src/devops_cli/roadmap/references/relevance.py`).
- **Evidence.** Length-capped item need, candidate path, description, license, and matched symbols.
- **Cuts file.** `src/devops_cli/roadmap/references/reference_relevance_cuts.json`.
- **Bands.** `continue` links the candidate; `review` omits it; `flag` omits it and logs the case.
- **Mode now.** `shadow`.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks) before enabling `on` (`#4672`, `#4847`).

### `premise.verdict`

- **Resolver chain.** `rule`, `model`, `fallback`.
- **Questions.** Binary `Yes` / `No` classification with calibration probability for item premise validity (`src/devops_cli/roadmap/steps/premise.py`).
- **Evidence.** Issue title, normalized body summary, and repository context capped within step token budget.
- **Cuts file.** `src/devops_cli/roadmap/steps/premise_cuts.json`.
- **Bands.** `continue` keeps the item eligible; `review` flags borderline premise fit; `flag` marks broken or superseded premises (`source:premise`).
- **Mode now.** `rule`.
- **Bar for `on`.** Deterministic premise-check rules hold in `rule` mode (`#5508`); enabling `on` requires satisfying `FIT_BAR_POINTS` in `decision_table.py` on labeled triage premise cases with zero false blocks.

### `docs.prose_claim`

- **Resolver chain.** `model`, `fallback` (`src/devops_cli/roadmap/steps/docs_audit_prose_claim.py`).
- **Questions.** Single `Noul` question `missing_implementation` judging whether a prose-only documentation claim lacks code support.
- **Evidence.** Document path, line number, capped claim text, and capped `git grep` code evidence for distinctive terms.
- **Cuts file.** `src/devops_cli/roadmap/steps/docs_audit_prose_claim_cuts.json` (start cuts with `cases: 0`).
- **Bands.** `continue` adds no group; `review` adds no group; `flag` adds one `possible missing implementation` group in mode `on`.
- **Mode now.** `off`.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks) before enabling `on` (`#8648`).

### `resolve.question_class`

- **Resolver chain.** `model`, `fallback` (`src/devops_cli/roadmap/resolve_question_class.py`).
- **Questions.** Six `Noul` questions (`K_TOOL`, `K_REC`, `K_DOC`, `K_BP`, `P_STEP`, `OWNER`) fitted on `gold_answers.json`.
- **Evidence.** Length-capped question text, source slot, rule class, and owner class.
- **Cuts file.** `src/devops_cli/roadmap/question_class_cuts.json`.
- **Bands.** `continue` keeps the rule class and its answer; `review` sends the question to an owner frame; `flag` sends the question to an owner frame and logs the case.
- **Mode now.** `off` (set to `shadow` after merge).
- **Bar for `on`.** At least 30 questions in `continue` with zero misclassified `OWNER` questions (< 10% loss at 95% confidence).

### `intake.proposal`

- **Resolver chain.** `rule`, `model`, `fallback` (`src/devops_cli/roadmap/intake/intake_proposal.py`). The rule reads the Conventional Commit title type when only type resolution applies; Jev answers proposal questions in the model step; the triage model is the fallback.
- **Questions.** Confidence and duplicate threshold checks aligned with `intake_jev` (`confidence`).
- **Evidence.** Capped candidate title, body excerpt, title type, and shortlist count.
- **Cuts file.** `src/devops_cli/roadmap/intake/intake_proposal_cuts.json` (holds prior cuts `0.60` and `0.90` with `cases: 0`).
- **Bands.** `continue` accepts the proposal with no duplicate flag; `review` reviews or falls back on low confidence; `flag` marks a duplicate candidate at threshold.
- **Mode now.** `off`.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` after at least 100 closed shadow items match the triage model with zero false duplicate flags.

### `brain.merge_same_need`

- **Resolver chain.** `model`, `fallback` (`shadow` mode until fitted).
- **Questions.** Single `Noul` question `same_need` (`src/devops_cli/roadmap/brain_merge.py`).
- **Evidence.** Length-capped pair titles, need lines, canonical `tool_id`, and member overlap ratio.
- **Cuts file.** `src/devops_cli/roadmap/brain_merge_same_need_cuts.json`.
- **Bands.** `continue` keeps entries apart; `review` forwards to consolidate judge; `flag` forwards and logs.
- **Mode now.** `shadow`.
- **Record.** No record in force keeps this point: ADR 0071, item 7, keeps only `brain.reference_relevance`. No production caller asks the point, and #9689 removes it.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks) before enabling `on` (`#4687`, `#4847`).

### `brain.entry_quality`

- **Resolver chain.** `model`, `fallback` (`shadow` mode until fitted).
- **Questions.** Single `Score` question `quality_risk` (`src/devops_cli/roadmap/brain_quality.py`).
- **Evidence.** Entry id, age in days, source open flag, usage count, support count, and ADR status.
- **Cuts file.** `src/devops_cli/roadmap/brain_entry_quality_cuts.json`.
- **Bands.** `continue` keeps deterministic score outcome; `review` flags for weekly improve; `flag` flags and logs.
- **Mode now.** `shadow`.
- **Record.** No record in force keeps this point: ADR 0071, item 7, keeps only `brain.reference_relevance`. No production caller asks the point, and #9689 removes it.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` (`CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES`, per-label minimums, and swapped-halves checks) before enabling `on` (`#4687`, `#4847`).

### `implement.repair_rounds`

- **Resolver chain.** `rule`, `fallback` (`asks_model: False`).
- **Questions.** None. The rule is the soft cap of the step `fix-checks`, in `src/devops_cli/roadmap/soft_cap_points.py` (`#9116`, `#9492`).
- **Evidence.** Counts only: `rounds`, `current` and `previous` (the errors of the failed check).
- **Cuts file.** `src/devops_cli/roadmap/soft_cap_repair_rounds_cuts.json`. It holds no cut.
- **Bands.** `continue` extends the cap by one round when the count fell (`roadmap.fix_checks.soft_cap_rounds` rounds ran, 3 by default); `flag` stops at the soft cap; `review` is not used by the rule.
- **Mode now.** `rule`, the default of `roadmap.decisions`.
- **Bar.** The rule of the job before it became a point (`#9116`). Each extension writes a `decision` line, and the run that ends the work writes one `decision outcome` line with the same id: `success` when the check turns green, else `failure`.

### `fix_conflict.soft_cap_rounds`

- **Resolver chain.** `rule`, `fallback` (`asks_model: False`).
- **Questions.** None. The rule is the soft cap of the job, in `src/devops_cli/roadmap/soft_cap_points.py` (`#9116`).
- **Evidence.** Counts only: `rounds`, `current` and `previous` (the conflicted files).
- **Cuts file.** `src/devops_cli/roadmap/soft_cap_conflict_rounds_cuts.json`. It holds no cut.
- **Bands.** `continue` extends the cap by one round when the count fell (`roadmap.fix_conflict.soft_cap_rounds` rounds ran); `flag` stops at the soft cap; `review` is not used by the rule.
- **Mode now.** `rule`, the default of `roadmap.decisions`.
- **Bar.** The rule of the job before it became a point (`#9116`). Each extension writes a `decision` line, and the run that ends the work writes one `decision outcome` line with the same id: `success` when the conflict clears, else `failure`.

### `refine.max_tries`

- **Resolver chain.** `rule`, `fallback` (`asks_model: False`).
- **Questions.** None. The rule is the soft cap of the job, in `src/devops_cli/roadmap/soft_cap_points.py` (`#9116`).
- **Evidence.** Counts only: `rounds`, `current` and `previous` (the open findings of the review).
- **Cuts file.** `src/devops_cli/roadmap/soft_cap_refine_tries_cuts.json`. It holds no cut.
- **Bands.** `continue` extends the cap by one round when the count fell (`roadmap.refine.max_tries` tries ran); `flag` stops at the soft cap; `review` is not used by the rule.
- **Mode now.** `rule`, the default of `roadmap.decisions`.
- **Bar.** The rule of the job before it became a point (`#4867`, `#9116`). Each extension writes a `decision` line, and the run that ends the work writes one `decision outcome` line with the same id: `success` when refine sets the item Ready, else `failure`.

## Planned decision points

| Point | Proposed chain | Bar before data / prerequisites |
| :--- | :--- | :--- |
| `stage.explore_stop` | `rule` / `model`, `fallback` | Offline: >= 90% settled checkpoints on held-out half cutting >= 20% calls; Live: >= 40 `on` runs with lower median calls and no rise in plan refusals. |
| `stage.tier_route` | `rule`, `model`, `fallback` | At least 100 runs with >= 15% per-merged-item cost reduction and no increase in stops (`#4284`). |
| `defect.route` | Undecided | Deferred until defect inventory establishes an ambiguity that deterministic rules cannot classify. |
