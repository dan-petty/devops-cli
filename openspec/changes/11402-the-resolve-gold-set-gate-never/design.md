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
- A score states how it was made, and the gate passes only a `live` score at the bar.
- The publish phase in mode `plan` prints what `render_resolve_plan` prints for a run in one process.

**Non-Goals:**

- No switch of `roadmap.resolve.mode` in the ConfigMaps, and no write of a live score into `src/devops_cli/roadmap/gold_score.json`: #11433 (open) does both after the release.
- No change to the gold answers, their classes, their quotes, or the gold bar.
- No change to the prompts or the tools of the answer run.

## Decisions

- **One live answerer for each case, built at the `base_commit` of the case.** `evaluate_gold_set` keeps its `answerer` parameter and gains `answerer_factory: Callable[[GoldCase], Answerer] | None`. With `replay=False` and no `answerer`, it builds one `SpendCap(limit_usd=settings.roadmap.resolve.run_cap_usd)` for the whole run and one `AgentAnswerer` for each case through the module function `live_answerer(case, repo_root, cap)` of `resolve_eval.py`: `model=get_task_model("refine")`, `source=repo_root`, `sha=case.base_commit`, `cap=cap`, and the `max_tool_calls` and `max_tokens` settings of `roadmap.resolve`. The model is resolved once, so a trial routing of the task does not change between cases of one score. A test of the command replaces `resolve_eval.live_answerer` with a stub, as `tests/roadmap/test_roadmap_resolve_phases.py:114` replaces `live_run_problem`.
  - The `AgentAnswerer` of a case holds `InvestigationTools(source=repo_root, sha=case.base_commit)`, and the source check of the scorer reads the same commit with `_BaseCommitReader`. So the tools of the run and the check of its quotes read one tree.
- **The gold set records the item of each case.** `GoldSet` gains `items: dict[int, GoldItem]`, where `GoldItem` is a frozen model with `extra="forbid"`, `title: str = Field(min_length=1)` and `body: str = ""`. The key is the item number. The task of the scorer builds `Item(number=case.item_number, title=item.title, url=..., body=item.body)`. A validator of `GoldSet` requires an item for each `case.item_number`, so a missing item fails the load and not a model call.
  - A GitHub issue body is optional: `gh api` answers `null` when an issue holds no body. The capture records `(.body // "")`, so a `null` body becomes `""`. The case then loads and the answer step receives the item that a real run receives, because `Item.body` defaults to `""` (`src/devops_cli/roadmap/stores/store.py:754`). `GoldItem.title` keeps `min_length=1`, because every issue holds a title.
  - The data comes from the issues of `dan-petty/devops-cli`. The 87 cases name 58 different items (count of `uv run python -c` over the fixture in the plan run), so the map holds one body for each of the 58 items and not 87 copies. The P_STEP and OWNER cases of an item read the item of its answer case.
  - Sample source: https://docs.github.com/en/rest/issues/issues#get-an-issue and the capture `uv run devops gh api repos/dan-petty/devops-cli/issues/<number> --jq '{title: .title, body: (.body // "")}'`.
- **Provenance is a field of the score, and the gate reads it.** `GoldScore` gains `provenance: GoldScoreProvenance | None = None`. `GoldScoreProvenance` is a frozen model with `mode: Literal["live", "replay"]`, `model: str | None = None`, `version: str`, `time: datetime` and `spend_usd: float = 0.0`. `gold_gate_problem` refuses a score whose provenance is `None`, whose mode is not `live`, or whose model, version or time is empty, with a new message that names the reason. The time is `datetime.now(UTC)`, the version is `devops_cli.__version__`, the model is the name of the model of the answer run (the same `getattr` form as `factory.py:253`), and the spend is `cap.spent_usd`.
  - The field is optional in the model, because the gate must name the absent mark as its reason, and because `GoldScore` of the tests of `gold_gate_problem` (`tests/roadmap/test_roadmap_resolve_answer.py:604-613`) is built from counts alone. The gate, and not the parser, is the place that decides.
  - The packaged `src/devops_cli/roadmap/gold_score.json` is rewritten as a record of the replay run that made it: `mode: "replay"`, no model, the version of the release that ships the change, the time of the rewrite and `spend_usd: 0.0`. So the file states the truth, and the gate refuses it for its replay mode.
- **A spent cap stops the case loop of the scorer.** The task of `pydantic-evals` catches `SpendCapReachedError`, sets `stopped = "spend_cap"` and records the spend. Every later case returns the label `STOPPED` and calls no answerer, so `matched` counts no later case and the score misses the bar. `GoldEvalReport` gains `spend_usd`, `stopped` and `cases_run`; `render_resolve_score` prints one line with the mode, model, version, time and spend, and the `resolve_stopped` message when the cap stopped the run.
  - `max_concurrency=1` keeps the loop sequential, so one flag of the closure is enough.
- **`--replay` keeps its exit status.** A replay run writes a score marked `replay`, calls no model, and exits 0 when its counts pass the bar, because it tests the scorer. The line of the rendered score names the mode, and the gate refuses the file. The command does not read the gate of its own score.
- **The plan data of the publish phase comes from the private state and the agent output.** `prepare` writes a `ResolveItemState(number, title, causes, questions)` for each allowed item into `ResolveRepoState` of `state/state.json`, which the `agent` phase cannot write. `publish` builds `ResolvedItemPlan(number, title, causes, questions)` from the state and sets `answers=ItemAnswers(entries=..., stopped=...)` from the new field `answers: tuple[ResolveAnswerEntryInput, ...]` of `ResolveItemResult`, which the `agent` phase fills from the `ItemAnswers` that `answer_item` returned. `ResolveAnswerEntryInput` holds the question index, the text, the source, the question class, the result, the answer class, the answer, the recommendation and the sources (kind, ref and digest). The `publish` phase re-checks that each entry names a question of the state of its item; an entry that names no question is dropped.
  - `ItemAnswers` holds `DecisionRecord`, and a pydantic model cannot hold the dataclass without `model_rebuild()` (probed: `PydanticUserError: M is not fully defined; you should define DecisionRecord`). So the agent output holds a plain model of the entries, and not `ItemAnswers` itself.
  - `item.title` of `ResolvedItemPlan` comes from the state and not from the agent output, because the state is the trusted copy.
  - `processed` of `ResolveResult` keeps its present count: the items of the agent output of that repository when the mode is `on`, and 0 otherwise.

## Risks / Trade-offs

- **A checkout without the `base_commit` of a case** gives `_BaseCommitReader.file` `None`, so the answer of that case is `NO_SOURCE` and the score misses the bar. The run never passes with no source. The scorer prints each source failure of `verify_gold_sources` already (`resolve_eval.py:207`).
- **The live run costs model calls.** 58 answer cases and 10 owner cases make one answer run each, and a `K_BP` answer or an owner frame makes a challenger call. The `roadmap.resolve.run_cap_usd` cap of `SpendCap` bounds the run, and a run that hits the cap misses the bar and writes a score that the gate refuses.
- **The bodies in the fixture age.** An issue that is edited after the capture keeps its captured body. That is the text of the case at the capture, as `rules_date` and `base_commit` do for the rules and the code.
- **A `live` score can be written by hand.** A person with the write access to the repository can state `live` in a JSON file. The gate proves the shape of the score, and the comment on #4780 carries the run that made it.

## Open Questions

- Whether the live run should be made in the cluster or on a workstation: the run reads the checkout at each `base_commit`, and the Service clones are shallow. This does not change the code of the change, and #11433 (open) names the run.
