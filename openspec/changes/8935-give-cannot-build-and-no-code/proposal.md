# Proposal: #8935

## Why

Refine has no complete route for an item that changes no file (#8935). `_settled_step_wait` returns the settled wait of a `person` step that holds `refine.cannot_build=true` before any rules check (`src/devops_cli/roadmap/refine/refine.py:3910-3921`), and `_early_step_wait` returns that wait before `_wait_state` reads the comments (`refine.py:4264-4265`, `refine.py:3937-3981`). So an old `cannot_build` wait never gets the new round that `docs/roadmap/refine.md:37` promises, and a reply of the owner never ends the wait. A probe of this checkout shows both defects: a New item with `refine.next_step=person`, `refine.cannot_build=true` and a `refine.rules` older than the constant, a second such item with no `refine.rules`, and a third with the present version all come back waiting with `NextStep.PERSON` and `refined: []`; the third item with an owner reply after the last refine comment comes back waiting too (`refined: []`, `waiting: [(1, <NextStep.PERSON: 'person'>)]`, measured 2026-12-15 with a scratch probe of the test store). The `agent` route of #8455 holds one command only: `CannotBuild.agent_command` is a `str` (`refine.py:504`) and the prompt admits one command (`src/devops_cli/ai/tasks/roadmap_refine_reply.md:8`). Refine also sets Ready an item whose whole work is live steps that no job can deliver: the stage and runner pods mount no Kubernetes token and the agent phase of the implement job holds no GitHub credential (`CONTEXT.md:154`, `k8s/devops/workflowtemplate-stage.yaml:74`, `k8s/devops/cronjob-runner.yaml:49`, `docs/roadmap/implement.md:54`).

## What Changes

- A `person` wait with `refine.cannot_build=true` leaves `_settled_step_wait` and gets its own check in `_still_waiting`. One shared helper decides whether rules older than `CONST_ROADMAP_REFINE_RULES_SINCE` set the wait, for the step `failed` and for this wait, so an item with `refine.rules` absent or older gets one new round. A wait that the present rules set stays.
- A reply of the owner, a member or a collaborator after the last refine comment ends a `cannot_build` wait, with the trust rule of an answer to an owner question (`refine.py:2811-2814`, `docs/roadmap/refine.md:108`). A reply of an unknown account or of a bot keeps the wait. The wait text names the trusted reply and the body edit (`src/devops_cli/lang/en/messages.py:3200-3202`).
- `CannotBuild.agent_command` becomes an ordered list of at most 10 commands, and a new constant `CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS` holds the limit (`src/devops_cli/config/constants.py`), with its row in `tests/roadmap/test_roadmap_limit_classes.py`. Refine records the list in `refine.agent_command` (`src/devops_cli/roadmap/stores/store.py:216`) as one command on each line, in order. A reply that holds more than 10 commands, an empty command, a placeholder or a command with a line break fails the reply check, and the round makes no write for it.
- `refine.agent_latest_start` uses the shortest retention window of the list (`agent_retention_days`, `src/devops_cli/roadmap/post_merge_step.py:104-107`).
- The class label `agent` (`messages.py:4590`) and the docstring of `_agent_lines` (`inbox.py:643`) stop saying "one-command".
- The inbox line of the class `agent` names the item and each command of the list, in order (`src/devops_cli/roadmap/inbox.py:682-706`, `docs/roadmap/inbox.md:31`). The comment that refine posts for the route names each command, in order.
- `src/devops_cli/ai/tasks/roadmap_refine_reply.md` and `src/devops_cli/ai/tasks/roadmap_refine_proposal.md` state that an item whose whole work is commands that an agent runs, and that changes no file, returns `cannot_build` with its commands and no proposal. Such an item gets no proposal, so it does not go Ready for the stage job.
- `CONST_ROADMAP_REFINE_RULES_SINCE` moves to `2026-12-15T00:00:00Z` (`src/devops_cli/config/constants.py:4057`), so each waiting item gets one round under the new rules. `docs/roadmap/refine.md:37` states the same value.
- `docs/roadmap/refine.md` (lines 37, 108 and 127) and `docs/roadmap/inbox.md:31` give the new wait, reply and command-list rules.
- The deltas of `roadmap-refine/waits`, `roadmap-refine-cannot-build` and `roadmap-inbox` carry the new requirement text. Archive writes them to `openspec/specs/` as the last commit of the pull request.

The change carries spec deltas: refine's next step, the job record, the reply schema, the inbox line and the posted comment are observable behavior of a command. It is no pure documentation change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/waits`: "A person wait that older rules set gets one new look" covers a `cannot_build` wait. "One-command items record next_step=agent" becomes "An agent route records an ordered command list", which holds the ordered list, the limit of 10 and the record. New: "A trusted reply ends a cannot_build wait" and "The latest start uses the shortest retention window".
- `roadmap-refine-cannot-build`: "Cannot-build result" holds the ordered command list of the no-file item. "No retry until the body changes" gains the trusted reply as a second end of the wait. New: "A cannot-build reply refuses more than 10 commands" and "A no-file item returns cannot_build with its commands".
- `roadmap-inbox`: "Agent inbox class lists open agent items and due plan bullets" shows each command of the list, in order.

## Impact

- `src/devops_cli/roadmap/refine/refine.py`: `_settled_step_wait` and `_settled_wait` lose the `cannot_build` branch, a new `_cannot_build_wait` gives the wait and ends it, `_failed_wait_restarted` becomes `_rules_wait_restarted` for both steps, `CannotBuild` holds the list, and `_cannot_build_refined`, `_cannot_build_marks` and `_log_attempt` read the list.
- `src/devops_cli/config/constants.py`: the new `CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS` and the moved `CONST_ROADMAP_REFINE_RULES_SINCE`.
- `src/devops_cli/lang/en/messages.py`: the comment of the route, the wait text, the join of the commands in the inbox line and the class label `agent` (`messages.py:4590`), which no longer says "one-command".
- `src/devops_cli/roadmap/inbox.py` (the line of the item and the docstring of `_agent_lines`, `inbox.py:643`, which no longer says "one-command"), `src/devops_cli/roadmap/refine/refine_judge.py`, `src/devops_cli/ai/tasks/roadmap_refine_reply.md`, `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`.
- `docs/roadmap/refine.md`, `docs/roadmap/inbox.md`, `tests/roadmap/refine/test_roadmap_refine_person_wait.py`, `tests/roadmap/refine/test_roadmap_refine_job_failure.py` (including `test_cannot_build_reply_posts_reason_and_evidence_and_waits_for_body_edit`, whose reply by `alice` (association `OWNER`) now ends the wait, so the test changes to a reply of an unknown account), `tests/roadmap/test_roadmap_inbox.py`, `tests/roadmap/test_roadmap_limit_classes.py`.
- No dependency, no workflow, no manifest and no other command. The change fits one pull request.

## Feasibility

Confirmed in this checkout at `dbc68fcae` (`origin/main` merged into the branch) on 2026-12-15, with no request to GitHub and no request to the cluster:

- **The `cannot_build` wait never reaches the rules check or the comments.** `_settled_step_wait` returns `_settled_wait(item, step)` for `NextStep.PERSON` with `_is_cannot_build(item)` (`refine.py:3916-3921`), and `_early_step_wait` returns it at once (`refine.py:4264-4265`). `_set_by_older_rules` runs only later (`refine.py:3791`), inside `_wait_still_on` (`refine.py:4401`), which the settled wait skips. `_failed_wait_restarted` gives the same restart to the step `failed` only (`refine.py:3799-3804`).
- **A probe reproduces both defects.** A scratch test file with the fakes of `tests/support/` (deleted before the commit) seeds three items with `refine.next_step=person` and `refine.cannot_build=true`: `refine.rules` `2026-12-03T18:00:00+00:00`, no `refine.rules`, and `2026-12-13T00:00:00+00:00`. `plan_refine` prints `refined: []` and `waiting: [(1, <NextStep.PERSON: 'person'>), (2, <NextStep.PERSON: 'person'>), (3, <NextStep.PERSON: 'person'>)]`, so the older two get no new round. The same seed with the present version and an owner comment after the last refine comment prints `refined: []` and `waiting: [(1, <NextStep.PERSON: 'person'>)]`, so the reply ends no wait. `uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_failed_wait.py`, the file of the sibling rule, prints `6 passed`, so the harness runs.
- **The reply schema holds one command.** `CannotBuild.agent_command: str = ""` (`refine.py:504`), its validator strips one string (`refine.py:506-514`), the prompt admits one command (`roadmap_refine_reply.md:8`), and the comment formats one (`messages.py:3194-3199`).
- **The record can hold the list.** A record value is a JSON string (`encode_job_record`, `src/devops_cli/roadmap/stores/store.py:1307-1321`), so the commands go in `refine.agent_command` joined by a newline, in order, and `>` is escaped. The key and its reader exist already (`store.py:216`, `inbox.py:682`).
- **The trust rule exists.** `_person_comments` keeps the comments of a person with write access and drops those of a bot and of the account that the job acts as (`refine.py:2811-2814`); `_wait_state` applies it to the replies of an item that asks an owner question (`refine.py:3967-3969`). `_since_wait_start` reads the comments after `refine.read_at`, else after the last refine comment (`refine.py:3827-3846`), and the round records `refine.read_at` (`refine.py:7237`).
- **The census of the code that reads `agent_command`.** `git grep -c "agent_command" -- src/devops_cli tests` gives 12 files and 36 lines. Each member:
  - `src/devops_cli/roadmap/refine/refine.py` (13 lines): change, the field, its validator, the comment, the marks, the result name and the log line.
  - `src/devops_cli/roadmap/inbox.py` (2): change, the line of the item.
  - `src/devops_cli/roadmap/refine/refine_judge.py` (1): change, the plan data of the review.
  - `src/devops_cli/lang/en/messages.py` (2): change, the comment of the route and the join of the inbox line.
  - `src/devops_cli/ai/tasks/roadmap_refine_reply.md` (2) and `src/devops_cli/ai/tasks/roadmap_refine_proposal.md` (1): change, the rule of the no-file item.
  - `src/devops_cli/roadmap/stores/store.py` (1): stays, the name of the key.
  - `src/devops_cli/roadmap/phases/agent.py` (4), `src/devops_cli/roadmap/phases/rebase.py` (1) and `src/devops_cli/roadmap/post_merge_step.py` (2): stay, they name the command that an agent runs in another job, not the reply field.
  - `tests/roadmap/refine/test_roadmap_refine_job_failure.py` (5) and `tests/roadmap/refine/test_roadmap_refine_person_wait.py` (2): change, the new tests and the calls of `CannotBuild`.
- **The population of old `cannot_build` waits is unverified in this run.** The run holds no GitHub credential, and the snapshot under `/run/roadmap/work/github` holds 12 issue bodies with no record block, so it counts none of the set. The issue gives 63 open items at 2026-12-06, 40 of them in devops-cli (dated text). The pending-agent check after the release is the census: it counts the records with `refine.cannot_build=true` and a `refine.rules` older than the new constant over the open items of each watched repository, and the result must be 0.
- **The docs state the old rule.** `docs/roadmap/refine.md:37` gives `2026-12-13T00:00:00+00:00` and names only the step `failed` for the new round; line 133 (in the section "Parts that cannot be built now", line 127) says the `cannot_build` wait ends with "no retry until the body changes"; `docs/roadmap/inbox.md:31` says "(one-command route)".

## Existing Tool Considered

The alternatives check of 2026-12-13 in the issue body records the verdict `none`, and it is right: the need is the wait, reply and record rules of the refine job, which live in this repository and in no open tool. `Temporal` (https://temporal.io/) is the open, maintained durable-execution platform that covers a wait for a person's reply, and the check of 2026-12-13 compared it. It lacks the refine wait rules, the GitHub reply trust rule and the ordered command list in the issue record, and it needs a server, workflow code and a worker that this project would keep. The change builds the rules in the code that already holds them: about 100,000 tokens and 4 hours of agent time to build, test, document and fix, as the issue states.

The change deletes internal code: the `agent_command: str` field and its single-command validator, the `PERSON` and `cannot_build` branch of `_settled_wait`, and the name `_failed_wait_restarted`, which becomes `_rules_wait_restarted`.
