# Proposal: #4808

## Why

#4808: the question resolver classes open questions, but it answers none. The census of 2026-11-11 (#4780) found a known answer for 58 of 113 sampled questions, and no job posts them. The evaluation of 2026-12-03 measured the cost: 33 refine lines on 20 items ended with `refine.failed_check=missing_source`.

## What Changes

- `devops roadmap resolve` gets an answer step (`src/devops_cli/roadmap/resolve_answer.py`). One pydantic-ai agent run for each item reads the checkout at its HEAD with the read-only investigation tools of refine (`search_code`, `list_files`, `read_file`).
- A source gate keeps an answer only when a source holds its quote: a `path:line` of the pinned commit, the page of a comment of the repository, or a read-only tool that runs again. The record keeps the SHA-256 of each source text.
- A post-check refuses an answer that gives an agent a step that AGENTS.md keeps for a person: a merge, a secret value, hardware, a release, an edit of `config.yaml` or a lower threshold. A repository setting (`devops tf converge`) and a homelab node (`devops infra`) are agent steps, so the post-check passes them.
- One challenger call tests each best-practice answer and each recommendation of an owner frame.
- An `OWNER` question gets the owner frame of #3077 and no answer. A `P_STEP` question becomes the criterion "Pending a person after the merge".
- A run stops before a model call that would take its spend above 0.10 USD. The limits of the step are settings of `roadmap.resolve` (ADR 0048): 6 questions an item, 60 requests and tool calls and 400,000 tokens an answer run, and the USD cap, which is a hard ceiling.
- The comment of an item holds the hash of its answers, and a round posts a comment only when the hash changes.
- The counter `devops_cli_roadmap_resolve_answers_total{class,result}` counts each question. The counter `devops_cli_roadmap_resolve_useful_total{useful}` counts each answered item once, 7 days after its answer.
- A run without `--plan` starts only with a stored gold-set score that passes the bar of #4808. The option `--source` names the checkout.
- The behavior of a command changes, so the change has a spec delta.

## Capabilities

- `roadmap-resolve`: modified and extended.

## Impact

- Commands: `devops roadmap resolve` gets `--source`, and its run without `--plan` needs the gold-set score.
- Telemetry: two new counters.
- Job record: the keys `resolve.answers_hash`, `resolve.answered_at` and `resolve.useful`.
- #4806 reads `resolve.answers_hash` and the question hashes. #4809 runs the command on a schedule in plan mode.
- Fits one pull request.

## Feasibility

- Checked on 2026-12-03 at `d7e0c07d3`: `src/devops_cli/roadmap/resolve.py` classed questions and answered none, and `git grep answers_hash` found no hit in `src`.
- `investigate` (`src/devops_cli/roadmap/refine/refine_investigation.py`) runs one agent with the read-only tools at a commit. `observe_llm_calls` (`src/devops_cli/ai/spend/ledger.py`) shows each recorded call with its `cost_usd`. pydantic-ai `Hooks(before_model_request=...)` runs before each request (`src/devops_cli/ai/client/factory.py` uses it).
- The premise of the gold-set criterion fails: no file holds the 58 gold answers (`git ls-files tests/golden` lists only `review_findings.json`), and #4780 keeps only the counts. This change builds the gate, which refuses a live run with no stored score. #8283 builds the gold set, its scorer, the fit of `resolve.question_class` and the live proof.

## Existing Tool Considered

The alternatives check of 2026-11-26 in the body of #4808 found no tool: Sourcegraph Cody verifies no `path:line` at a pinned commit, no comment quote and no command digest. The change uses pydantic-ai for the agent run and the challenger, the investigation tools of refine, the owner frame of #3077 and `observe_llm_calls`. It builds the source gate, the post-check, the spend cap and the answers hash. Written cost: about 120,000 tokens and 4 hours to build, keep and fix them. The change deletes `_render_resolve_comment`, `_serialized_classes` and `_has_existing_resolve_comment` of `resolve.py`, which the answers comment replaces.
