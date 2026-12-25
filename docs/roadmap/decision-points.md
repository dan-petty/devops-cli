# Decision points catalogue

This catalogue lists every named decision point in the roadmap workflows (`src/devops_cli/roadmap/decision_registry.py`, [ADR 0044](../adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md)). Each point sets its **bar** before the fit runs. Bars come from data limits or the oracle, never guesses, and fitted cuts live in the JSON file of each point rather than in source constants.

## Registered decision points

### `alternatives.reply_fixable`

- **Resolver chain.** `rule`, `fallback` (`asks_model: False`).
- **Questions.** None (deterministic refusal-code classifier in `src/devops_cli/roadmap/alternatives_reply_fixable.py`).
- **Evidence.** Counts only (`code` and `earlier_code`).
- **Cuts file.** `src/devops_cli/roadmap/alternatives_cuts.json`.
- **Bands.** `continue` keeps the 3-day retry wait, also for a run that stops with `schema_broken`; `review` returns a refused reply once when the mode is `on`, and the job returns once for each code of the `fixable_codes` table when the mode is not `on`; `flag` marks flagged refusals.
- **Mode now.** `rule`.
- **Bar.** Deterministic schema-code check proven on recorded refused alternatives replies (`#4864`), needing no model resolver.

### `alternatives.adr_conflict_asked`

- **Resolver chain.** `model`, `fallback`.
- **Questions.** Single `Noul` question `asks_rejected_option` (`src/devops_cli/roadmap/adr_conflict_asked.py`).
- **Evidence.** Length-capped ADR title, rejected option, options section of the ADR, quote of the item and title of the item.
- **Cuts file.** `src/devops_cli/roadmap/adr_conflict_asked_cuts.json`.
- **Bands.** `continue` keeps the recorded conflict; `review` and `flag` only write the decision record, because the point runs in `shadow` and the check records the conflict for each band.
- **Where it runs.** The `agent` phase of the alternatives job asks the question, because only that container holds the model key ([ADR 0061](../adr/0061-agent-containers-hold-no-github-credential.md)). Its pod log holds the decision record. The `publish` phase confirms and records the conflict, and asks nothing.
- **Mode now.** `shadow`, the default of `roadmap.decisions`.
- **Bar for `on`.** Must satisfy `FIT_BAR_POINTS` in `decision_table.py` on the conflicts that a person labels (`#9028`) before enabling `on`.

### `brain.reference_relevance`

- **Resolver chain.** `model`, `fallback` (runs only on public repositories; private repositories skip per ADR 0071 item 7).
- **Questions.** Single `Noul` question `off_need` (`src/devops_cli/roadmap/references/relevance.py`).
- **Evidence.** Length-capped item need, candidate path, description, license, and matched symbols.
- **Cuts file.** `src/devops_cli/roadmap/references/reference_relevance_cuts.json`.
- **Bands.** `continue` links the candidate; `review` omits it; `flag` omits it and logs the case.
- **Mode now.** `off`. The reference step runs in the `publish` phase, because it reads GitHub. That container holds no model key ([ADR 0061](../adr/0061-agent-containers-hold-no-github-credential.md)), so in the cluster each request would fail with HTTP 401 (`#11159`). ADR 0071 item 7 gives the mode `shadow`, which waits for a phase that has the model key. `#10673` closed as not planned, and the point stays `off`.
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

## Fit a point from logged inputs

A point that is `off` writes no decision record. When the log and public sources hold each input of its question, ask the questions again and use the existing fit. Do these steps for `brain.reference_relevance`:

1. Read the lines `The reference step of #<n> verified <url> (<provider>, mode plan: not written) for the query: <query>.` from Loki. Read the field `repo` of the line too, because two repositories can have the same number. Skip a line with no query.
2. Label each link `relevant` or `not relevant` to its item, with two agents. Leave out a link when the labels do not agree. Label before you read an answer of the model.
3. Build one `RelevanceCase` for each link: `need` is the title of the item, `symbols` is the query, `path` and `snippet` are the file and the lines of the permalink, and `description` and `license` come from the GitHub repository.
4. Ask with `ResolverChain(REFERENCE_RELEVANCE, Mode.SHADOW, model_name=..., settings=...).decide(...)`, one question at a time. `model_name` is the decision model of the settings, and the chain stops with an error without it. Keep each `DecisionRecord` whose resolver is `model`.
5. Write one `OutcomeRecord` for each decision, with the same `id` and `point`. The fields `weight` (1 for each link) and `result` (the label) are also necessary. Set `must_run` to true for a link that is not relevant.
6. Call `fit_point_cuts` of `src/devops_cli/roadmap/outcome_fit.py` with the cuts file of the point and these records. It applies the minimums and the swapped halves of `FIT_BAR_POINTS`, and then checks the cuts again after the clamp. When the clamped cuts miss the bar, it returns them with `halves_passed` false if they lose no more cases that must run, and no more of their weight, than the cuts that they replace. Else it returns the previous cuts. When the clamped cuts miss the bar, it also returns the previous cuts if these and the records hold other questions, such as a new or a removed one. Put the returned cuts in the cuts file.

While `halves_passed` is false, keep the point `off` and record the numbers on the issue. For a point of `FIT_BAR_POINTS`, the settings refuse mode `on` with such a file, and each command that loads them stops. So take a point that is `on` out of `on` before you merge the file. The settings do not check the other points.

## Planned decision points

| Point | Proposed chain | Bar before data / prerequisites |
| :--- | :--- | :--- |
| `stage.explore_stop` | `rule` / `model`, `fallback` | Offline: >= 90% settled checkpoints on held-out half cutting >= 20% calls; Live: >= 40 `on` runs with lower median calls and no rise in plan refusals. |
| `stage.tier_route` | `rule`, `model`, `fallback` | At least 100 runs with >= 15% per-merged-item cost reduction and no increase in stops (`#4284`). |
| `defect.route` | Undecided | Deferred until defect inventory establishes an ambiguity that deterministic rules cannot classify. |
