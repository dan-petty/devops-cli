# Proposal: #11402

## Why

The gold-set gate of `devops roadmap resolve` never asks a model (#11402). `devops roadmap eval resolve` passes no answerer to `evaluate_gold_set`, so a run replays the field `recorded_reply` of each gold case. Every one of the 58 answer cases holds the gold answer as its recorded reply, so the score is always 58 of 58, and the score file `src/devops_cli/roadmap/gold_score.json` records no sign of a replay. The gate that holds `roadmap.resolve.mode: plan` until a model proves itself (`k8s/devops/configmap.yaml:342`, `k8s/devops/configmap-sandbox.yaml:333`) therefore measures nothing, and the publish phase in mode `plan` prints item titles only, so the weekly log of the `roadmap-resolve` CronWorkflow gives no evidence of the plan either.

## What Changes

- Without `--replay`, `devops roadmap eval resolve` runs the live `AgentAnswerer` on the model of the task `refine`, one gold case at a time, at the `base_commit` of the case, with the title and the body of the item of the case. It stops at the cap of a gold run, 1.00 USD, and prints the spend. `--replay` stays, for the tests of the scorer, and calls no model.
- The gold set gives each case its item. `tests/fixtures/roadmap_eval/resolve/gold_answers.json` records the title and the body of each of the 58 items, with no refine block and no job record, because the refine block holds the answers of the questions. The issue bodies of today hold 43 of the 58 gold answers word for word, and the recorded bodies hold none.
- A live answer matches when its class is the gold class, it cites the file that the gold answer cites, and the challenger finds nothing in it that the gold answer does not support. A source of the kind `command` runs at the base commit of the case.
- An owner case counts as answered only when the model answered it. An owner case with no result, because its answer run stopped or failed, is no pass, and the command prints it.
- The gold score records how it was made: the mode (`live` or `replay`), the model, the version, the time and the spend. The packaged `src/devops_cli/roadmap/gold_score.json` becomes a record of the replay run that it is.
- The gold-set gate refuses a score that is not marked `live`, that holds no mode, model, version or time, that another model than the configured model of the task `refine` made, or whose counts miss the bar. The present score therefore stops mode `on` until a live run at the bar exists.
- The publish phase in mode `plan` prints each question with its class, result, answer and sources, as `render_resolve_plan` prints a run in one process, and names an item whose answer run stopped. The `agent` phase records the entries of each item in its typed output, and `publish` fills the plan from them.
- The first live gold run and the switch of `roadmap.resolve.mode` to `"on"` in the two ConfigMaps are not in this change: #11433 (open) runs the live gold set after the release and makes the switch at the bar, or files the failure classes below it.

A devops command, its output and the messages of the gate change, so the change carries a spec delta on `roadmap-resolve`.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-resolve`: the gold-set scorer runs the live answerer by default and records the provenance of its score, the gate refuses a score that no live run of the configured model made, the gold set gives each case its item title and body, and the publish phase in mode `plan` prints each question with its class, result, answer and sources.

## Impact

- Source: `src/devops_cli/roadmap/resolve_eval.py`, `src/devops_cli/roadmap/resolve_measure.py`, `src/devops_cli/roadmap/resolve_phases.py`, `src/devops_cli/roadmap/resolve.py`, one constant in `src/devops_cli/config/constants.py`, and the roadmap messages and help of `src/devops_cli/lang/en/`.
- Data: `tests/fixtures/roadmap_eval/resolve/gold_answers.json` gains the title and body of the 58 items, and `src/devops_cli/roadmap/gold_score.json` records its provenance as a replay.
- Tests: `tests/roadmap/test_roadmap_resolve_eval.py`, `tests/commands/test_roadmap_eval_resolve.py`, `tests/roadmap/test_roadmap_resolve_phases.py`, `tests/roadmap/test_roadmap_resolve_answer.py` and `tests/roadmap/test_roadmap_resolve.py`, whose live run started on the packaged score. `tests/support/resolve_gold.py` is the fake of the live answer step.
- Documentation: `devops docs generate` rewrites `docs/commands/roadmap.md` from the help of the command.
- Cost: one live run of the gold set makes 68 answer runs of the task `refine` with read-only tools and at most one challenger call for each answer that it compares with the gold answer. The runs of CronWorkflow `roadmap-resolve` of 2026-12-24 cost 0.024 to 0.032 USD for 5 items each, so a gold run costs about 0.27 to 0.37 USD. The cap of 1.00 USD bounds it.
- A checkout that lacks the `base_commit` of a gold case scores that case below the bar and never above it: the source check reads `git show <commit>:<path>` and answers nothing for a commit it cannot read (`OfflineSources` of `src/devops_cli/roadmap/resolve_phases.py`), so the answer of the case gets the result `NO_SOURCE`.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` `b81868ee5` (version 0.424.7) in the plan run:

- `resolve_cmd` calls `evaluate_gold_set(gold, replay=replay, write_score=True, repo_root=source)` with no answerer (`src/devops_cli/commands/roadmap_eval_resolve.py:37-42`), and `evaluate_gold_set` takes `ReplayAnswerer(gold.cases)` when `answerer` is `None` (`src/devops_cli/roadmap/resolve_eval.py:209-212`). `ReplayAnswerer.answer` returns `recorded_reply` of the case (`resolve_eval.py:129-133`).
- `uv run devops roadmap eval resolve --replay` printed `Resolve gold set [PASS]: 58/58 answers matched, 19/19 P_STEP criteria, 0/10 OWNER answered.` and wrote a score file with six integer fields and no mode, model, version or time.
- `src/devops_cli/roadmap/gold_score.json` holds the same six integer fields. `live_run_problem` reads it and `gold_gate_problem` checks the counts only (`src/devops_cli/roadmap/resolve_measure.py:72-101`), so the packaged score passes the gate today.
- `uv run python -c` over `tests/fixtures/roadmap_eval/resolve/gold_answers.json` counted 87 cases: 58 answer, 19 `P_STEP`, 10 `OWNER`; the 87 cases name 58 different items; every case holds the same 10 keys and no key holds an item body or title; all 87 pin `base_commit` `93ea70f817312b11bb92c103fda7164d117d6e0a`. Of the 58 answer cases, each `recorded_reply` holds the same `answer`, `answer_class` and `sources` as its `answer` and `ref`; the tool that checks this is `uv run python -c "import json; d=json.load(open('tests/fixtures/roadmap_eval/resolve/gold_answers.json')); ans=[c for c in d['cases'] if c['recorded_reply']]; print(len(ans), sum(c['recorded_reply']['answers'][0]['answer']==c['answer'] for c in ans))"`, which prints `58 58`.
- `evaluate_gold_set` builds `Item(number=..., title=f"Gold #{...}", body="")` (`src/devops_cli/roadmap/resolve_eval.py:220-225`), so the answer run of a case reads no issue text today.
- `publish_resolve` builds `ResolvedItemPlan(..., causes=(), questions=(), answers=None)` (`src/devops_cli/roadmap/resolve_phases.py:752-759`), so `render_resolve_plan` prints the item title only (`src/devops_cli/roadmap/resolve.py:595-611`).
- `k8s/devops/configmap.yaml:341-343` and `k8s/devops/configmap-sandbox.yaml:332-334` hold `resolve: {mode: plan, limit: 5}`.
- `AgentAnswerer` (`src/devops_cli/roadmap/resolve_answer.py:564`) runs on the model of the task `refine` at commit `sha` of a checkout, with `SpendCap` (`resolve_answer.py:521`) and `InvestigationTools` that read files with `git -C <checkout> show <sha>:<path>` (`src/devops_cli/roadmap/refine/refine_investigation.py:324-364`).

## Existing Tool Considered

No open tool covers the need, as the alternatives check in the body of #11402 records (verdict `none`, `Tool: none found` on 2026-12-25): no tool calls the `AgentAnswerer` of this repository, gates `roadmap.resolve.mode` on a live score, or prints the publish-phase resolve plan. The change uses the tools the repository already holds: `pydantic-evals` scores the cases, `AgentAnswerer` of `src/devops_cli/roadmap/resolve_answer.py:564` is the live answer step, `SpendCap` (`resolve_answer.py:521`) is the spend limit, and the challenger call of `AgentAnswerer` compares an answer with the gold answer. The reader of the publish phase, `OfflineSources`, replaces the reader of the scorer.

Cost to build: about 350 lines of source, about 30k tokens, and about 1 day elapsed. Cost to keep and fix: about 5k tokens. The change deletes no internal code; it replaces the silent `ReplayAnswerer` fallback of `resolve_eval.py:209-212` with the live answerer as the default and keeps `--replay` for the scorer tests.
