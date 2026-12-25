# Design

## Context

See `proposal.md` for the problem. The facts that shape the design, each with its proof in the plan run:

- `evaluate_gold_set` (`src/devops_cli/roadmap/resolve_eval.py:193-274`) takes an optional `answerer` and falls back to `ReplayAnswerer(gold.cases)` when `replay` is false and `answerer` is `None` (lines 209-212). The task of `pydantic-evals` runs one case at a time (`max_concurrency=1`, line 242) and builds `Item(number, title=f"Gold #{number}", url, body="")` (lines 220-225).
- `answer_item` calls `answerer.answer` once for a question set when it holds an `ANSWERABLE` or an `OWNER` question (`src/devops_cli/roadmap/resolve_answer.py:433-434`). `P_STEP`, `FORM` and `WAIT` questions make no call, and `_entry` decides them by rule (lines 383-397).
- `AgentAnswerer` (`resolve_answer.py:564-652`) takes `model`, `source`, `sha`, `cap`, `max_tool_calls` and `max_tokens`; it builds `InvestigationTools(source, sha)` (line 579) and calls `self.cap.check()` before each run (lines 594 and 640). `SpendCap` (`resolve_answer.py:521-560`) raises `SpendCapReachedError` when the next call would pass `limit_usd`.
- `agent_resolve` builds its live answerer as `AgentAnswerer(model=get_task_model("refine"), source=checkout, sha=..., cap=SpendCap(limit_usd=prepared.run_cap_usd), ...)` (`src/devops_cli/roadmap/resolve_phases.py:514-531`).
- `_BaseCommitReader.file` answers `None` when `git show <commit>:<path>` fails (`resolve_eval.py:102-107`), and `verify_source` then rejects the source.
- `publish_resolve` builds `ResolvedItemPlan(..., causes=(), questions=(), answers=None)` (`resolve_phases.py:752-762`); `render_resolve_plan` prints the questions and answers of an item only when `answers` is set (`src/devops_cli/roadmap/resolve.py:595-611`). `publish` mounts the run folder read-only, which holds `work/` and `out/`, and the private `state/` (`k8s/devops/workflowtemplate-roadmap-resolve.yaml:248-253`); the `agent` phase does not mount `state/` (lines 182-183).
- The packaged score `src/devops_cli/roadmap/gold_score.json` holds six integers and no mode, model, version or time. `GoldScore` (`src/devops_cli/roadmap/resolve_measure.py:59-69`) has a field for each of the six, and `gold_gate_problem` (lines 72-101) reads only the counts.
- `devops_cli.__version__` is the version string that other modules of the repository record (`src/devops_cli/roadmap/job_result.py:43`). The model name of a pydantic-ai model is `getattr(model, "model_name", getattr(model, "model_id", "unknown"))` as in `src/devops_cli/ai/client/factory.py:253`.

## Goals / Non-Goals

**Goals:**

- The default run of `devops roadmap eval resolve` asks the live answerer for each answer case.
- A right live answer can pass the bar, and an answer that the prompt holds cannot help it.
- A score states how it was made, and the gate passes only a `live` score of the configured model at the bar.
- The publish phase in mode `plan` prints what `render_resolve_plan` prints for a run in one process.

**Non-Goals:**

- No live run of the gold set, no switch of `roadmap.resolve.mode` in the ConfigMaps, and no write of a live score into `src/devops_cli/roadmap/gold_score.json`: #11433 (open) does these after the release.
- No change to the gold answers, their classes, their quotes, or the counts of the gold bar.
- No change to the prompts or the tools of the answer run.

## Decisions

- **One live answerer for each case, built at the `base_commit` of the case.** The function `live_answerers(repo_root, cap)` of `resolve_eval.py` resolves the model of the task `refine` one time, and gives a function from a case to its `AgentAnswerer`: `source=repo_root`, `sha=case.base_commit`, the shared `cap`, and the `max_tool_calls` and `max_tokens` settings of `roadmap.resolve`. `evaluate_gold_set` takes it for a live run, and one `ReplayAnswerer` for `--replay`. A test replaces `resolve_eval.live_answerers` with the fake `LiveGoldFake`, and one test runs the real function on the model fake.
  - The parameter `answerer` of `evaluate_gold_set` goes away. No caller used it, and with `None` it gave the silent replay.
  - `P_STEP` cases call no answerer, because a rule decides them.
- **The gold run has a cap of its own, 1.00 USD.** `roadmap.resolve.run_cap_usd` is 0.10 USD, a hard ceiling (ADR 0048) for a job run of 5 items. A gold run asks the model for 68 cases. The runs of CronWorkflow `roadmap-resolve` of 2026-12-24 cost about 0.0055 USD for each item, so a gold run costs 0.27 to 0.37 USD, and the cap of the job stops it at about case 18. `CONST_ROADMAP_RESOLVE_GOLD_RUN_CAP_USD` holds the cap, as `CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD` does for the split row. The setting of the job stays.
- **The gold set records the item of each case, with no refine block and no job record.** `GoldSet` gains `items: dict[int, GoldItem]`, where `GoldItem` is a frozen model with `extra="forbid"`, `title: str = Field(min_length=1)` and `body: str = ""`. The key is the item number. A validator of `GoldSet` requires an item for each `case.item_number`, so a missing item fails the load and not a model call.
  - The refine block of an item holds the answers of its questions. The bodies of 2026-12-25 hold 43 of the 58 gold answers word for word in it, so a run with these bodies measures a copy. The recorded body is the text of `split_record`, then the text outside the refine block (`extract_section_and_outside` of `src/devops_cli/roadmap/body_hash.py`), then `redact_text`. A test fails when a body holds the answer of its case, a refine block or a job record.
  - The data comes from the 58 issues of `dan-petty/devops-cli`, a public repository, on 2026-12-25. No item is of another repository. The text outside the blocks holds no internal host name.
  - An issue with no body records an empty body, as `Item.body` defaults to `""` (`src/devops_cli/roadmap/stores/store.py:754`).
- **A match is the class, the file of the source and the content of the answer.** The scorer compared the string `path:line` of a source with the gold string. A live answer that cites the right file with a range of lines then never matches: the citations of refine for the same questions name the gold file in 50 of 51 cases and the gold line in 9.
  - The file of a `path` source is its path, and the file of a `command` source is its argument `path`. The reader of the scorer gave no result for a command, so each such source failed. The scorer now uses the reader of the publish phase at the base commit, `OfflineSources`, which runs the read-only tools.
  - The text of the answer goes to the challenger with the gold answer as its quote: `refutes(answer, [case.answer])`. With no such check, the answer "Nothing is known about this." with the gold source matches. `ReplayAnswerer` refutes nothing.
- **An owner case with no result is no pass.** An owner case ends with a frame, with an answer, or with no result. The scorer counted each case with no frame as answered. `GoldScore` gains `owner_failed`, the count of the owner cases with no result, and the bar and the gate need 0 of them. `GoldEvalReport` gains `misses`, which names each case with another result than its class, and the message of an answer run that raised.
- **Provenance is a field of the score, and the gate reads it.** `GoldScore` gains `provenance: GoldScoreProvenance`, a frozen model with `mode`, `model`, `version`, `time` and `spend_usd`. Each mark is optional in the model, so the gate can name the mark that a file does not hold. `gold_gate_problem` refuses the mode `replay`, then an absent mark, then a model that is not the configured model of the task `refine`, and then the counts.
  - The model is the value of the setting for the task `refine`, which `get_task_model("refine")` runs when no item is given. So a change of the setting closes the gate until a gold run of the new model exists.
  - The packaged `src/devops_cli/roadmap/gold_score.json` is the output of a replay run of this change. So the file states the truth, and the gate refuses it for its replay mode.
- **A spent cap stops the case loop of the scorer.** The task of `pydantic-evals` catches `SpendCapReachedError` and sets `stopped = "spend_cap"`. Every later case has no result and calls no answerer, so a stopped run misses the bar. `max_concurrency=1` keeps the loop sequential.
- **`--replay` keeps its exit status.** A replay run writes a score marked `replay`, calls no model, and exits 0 when its counts pass the bar, because it tests the scorer. The output names the mode and why the gate refuses the score.
- **The plan data of the publish phase comes from the private state and the agent output.** `prepare` writes a `ResolveItemState(number, title, causes, questions)` for each allowed item into `ResolveRepoState` of `state/state.json`, which the `agent` phase cannot write. `publish` builds each `ResolvedItemPlan` from the state and sets its answers from the new field `answers` of `ResolveItemResult`, which the `agent` phase fills from the `ItemAnswers` that `answer_item` returned. `ResolveAnswerEntryInput` holds the question index, the text, the result, the answer class, the answer, the recommendation and the sources (kind, ref and digest). An entry whose index and text name no question of the state is dropped, and an item that the state does not hold is not printed.
  - `ItemAnswers` holds `DecisionRecord`, and a pydantic model cannot hold the dataclass without `model_rebuild()`. So the agent output holds a plain model of the entries, and not `ItemAnswers` itself.
  - `render_resolve_plan` names an item whose answer run stopped, before its questions.

## Risks / Trade-offs

- **A checkout without the `base_commit` of a case** gives no text for a source, so the answer of that case is `NO_SOURCE` and the score misses the bar. The run never passes with no source.
- **The challenger can refute a right answer.** It refutes an answer that adds a claim that the gold answer does not hold. The output names such a case `WRONG_ANSWER`, so the first live run (#11433) shows whether the check is too strict.
- **The bodies in the fixture age.** An issue that is edited after the capture keeps its captured body, as `rules_date` and `base_commit` keep the rules and the code.
- **A `live` score can be written by hand.** A person with write access to the repository can state `live` in a JSON file. The gate proves the shape of the score, and the comment on #4780 carries the run that made it.

## Open Questions

- Whether the live run is made in the cluster or on a workstation: the run reads the checkout at each `base_commit`, and the Service clones are shallow. This does not change the code of the change, and #11433 (open) names the run.
