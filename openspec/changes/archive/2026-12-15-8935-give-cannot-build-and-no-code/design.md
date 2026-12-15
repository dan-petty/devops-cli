# Design

## Context

See proposal.md - Why. Three paths of the refine job hold the rules that this change moves.

- **The wait of an item that nothing changed for.** `_still_waiting` first asks `_early_step_wait`, which returns a settled wait from `_settled_step_wait` (`src/devops_cli/roadmap/refine/refine.py:3910-3921`, `refine.py:4264-4265`). A settled wait reads no comment and makes no model call: a body edit alone ends it. Every other wait goes to `_wait_state` (`refine.py:3937-3981`) and `_wait_still_on` (`refine.py:4377-4422`), which read the comments once, end the wait on a reply after `refine.read_at` (`_since_wait_start`, `refine.py:3827-3846`), and end a `person` or `blocked` wait that older rules set (`_set_by_older_rules`, `refine.py:3791`).
- **The rules restart.** `_failed_wait_restarted` gives the step `failed` one new round when its `refine.rules` is absent or older than `CONST_ROADMAP_REFINE_RULES_SINCE` (`refine.py:3799-3804`). `_resolve_tries` reads it too (`refine.py:5018`). The constant is `2026-12-13T00:00:00Z` (`src/devops_cli/config/constants.py:4057`), and every round records it as `refine.rules` (`refine.py:7220`).
- **The agent route.** `CannotBuild.agent_command` is a `str` with a placeholder check (`refine.py:497-514`). `_cannot_build_refined` formats one command into the comment (`refine.py:5284-5295`), `_cannot_build_marks` writes `refine.agent_command` and `refine.agent_latest_start` (`refine.py:7180-7200`), `_log_attempt` and `apply_refine` read the field for truth (`refine.py:7303`, `refine.py:7461`), and the review passes it as plan data (`src/devops_cli/roadmap/refine/refine_judge.py:242`). A record value is a JSON string of one flat key map (`encode_job_record`, `src/devops_cli/roadmap/stores/store.py:1307-1321`), so a list needs one text that the readers split.

Constraints: a settled wait reads no comment, because a round must not spend GitHub calls on each waiting item (`refine.py:4264-4265`); `inbox.py` already imports from `refine.py` (`src/devops_cli/roadmap/inbox.py:73`), so one helper can serve both; the JSON schema of the reply comes from the pydantic model, so a `max_length` on the field reaches the model.

## Goals / Non-Goals

**Goals:**

- One rule and one helper for the rules restart of a `failed` step and of a `cannot_build` wait.
- A `cannot_build` wait that ends on a trusted reply, on a body edit, or on older rules, and reads no comment while its count of comments does not move.
- An ordered list of at most 10 commands in the reply, the record, the comment and the inbox line, with one reader of the stored text.
- The shortest retention window of the list as the latest start.

**Non-Goals:**

- A Service row, an Argo Workflow or a Job phase for live steps. The Job pods have no Kubernetes token by design (`CONTEXT.md:154`).
- A new record key, a new command, a new option or a new setting.
- A change of the trust rule: the owner, a member and a collaborator answer, and a bot or an unknown account does not.

## Decisions

### The `cannot_build` wait leaves `_settled_step_wait`

`_settled_step_wait` keeps the step `failed`, `edit` and `agent` only. A new `_cannot_build_wait(item, comments_on, questions)` handles `NextStep.PERSON` with `_is_cannot_build(item)` in the `match` of `_still_waiting`, before the cycle and release checks. It returns no wait when `_rules_wait_restarted(item)` holds, and otherwise it reads the comments once when `str(item.comments)` differs from `refine.comments_seen`, ends the wait on a trusted reply, and returns the wait with the new count as `refine.comments_seen`. The branch of `_settled_wait` for `PERSON` with `_is_cannot_build` goes, because no caller reaches it.

- Rejected: keep the wait in `_settled_step_wait` and pass it the comment reader and the actor. Its docstring and its callers make it the place that reads nothing (`refine.py:4264-4265`), and two of its three steps would then read comments.
- Rejected: a body edit on each waiting item. The issue names 63 such items at 2026-12-06, and the edit fixes one item until the next rules move; the cause is in `_settled_step_wait` (`refine.py:3916-3921`).

### One helper decides the rules restart

`_failed_wait_restarted` becomes `_rules_wait_restarted(item)`: `refine.rules` absent counts as older, else it compares with `CONST_ROADMAP_REFINE_RULES_SINCE`. `_settled_step_wait` and `_cannot_build_wait` call it, and `_resolve_tries` keeps its call.

- Rejected: `_set_by_older_rules` for the `cannot_build` wait. It falls back to the time of refine's last comment when the record holds no version (`refine.py:3791-3796`), so a wait that a round of the present rules wrote on an old comment would count as older and get a second round. The step `failed` already counts a missing version as older (`refine.py:3799-3804`), and the `cannot_build` wait takes the same rule.

### The wait text names both ends

`refine_cannot_build_wait` (`src/devops_cli/lang/en/messages.py:3200-3202`) becomes "This item cannot be built as written. A body edit, or a reply by the owner, a member or a collaborator, makes refine try again." The round posts no new comment for a reply that ends the wait, because the next round writes its own comment.

### The reply holds an ordered list

`CannotBuild.agent_command: list[str] = Field(default_factory=list, max_length=CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS)`, with a validator that strips each command, refuses an empty text, a placeholder and a command that holds a line break, and keeps an empty list. The line break check is needed because `agent_commands(record)` splits the stored value on the newline, so one command with a line break would read back as two commands. The constant is 10 and lives in `src/devops_cli/config/constants.py` with its row in `tests/roadmap/test_roadmap_limit_classes.py`, because a limit of a roadmap job is a `CONST_ROADMAP_` name in `config/` (`CONTRIBUTING.md`, section 5, row "Constant").

- Rejected: keep `str` and join the commands with `&&`. The inbox and the record then show one opaque line, the steps are hidden from the agent that runs them, and a command that holds a quote breaks the join.
- Rejected: a new key `refine.agent_commands` that holds a JSON array. It is a second key for one value, and the value is still a string in the record (`store.py:1307-1321`).

### The record holds the commands one on each line

`refine.agent_command` holds the commands joined by a newline, in order. `encode_job_record` writes it as one JSON string and escapes each `>` (`store.py:1314-1321`), so the block stays one line of the body. One function `agent_commands(record)` in `refine.py` splits the value into the tuple of commands; the `NextStep.AGENT` branch of `_settled_wait` (`refine.py:3924-3934`), the comment and `inbox.py` call it. A record that the old code wrote holds one command and reads as a list of one.

- Rejected: store the value as JSON text. `devops roadmap explain` and the inbox would show brackets and quotes, and each reader would parse the text again.

### The shortest retention window sets the latest start

`_cannot_build_marks` uses `min(agent_retention_days(command) for command in commands)`, and `agent_retention_days` stays as it is (`src/devops_cli/roadmap/post_merge_step.py:104-107`). A list that holds a Tempo command starts no later than 7 days after the round.

### The inbox line and the comment name each command

The class label `agent` (`messages.py:4590`) and the docstring of `_agent_lines` (`inbox.py:643`) say "one-command" and change to the wording of a list of commands. The inbox subject and the clear text keep their `{command}` placeholders (`messages.py:4642`, `messages.py:4703-4706`). The item line passes each command in a code span, joined by the new message `inbox_agent_command_join` (`", then "`), so one line names the item and each command in order. The comment of the route becomes `refine_agent_commands_comment` with one numbered line for each command, in order.

- Rejected: one inbox line for each command of one item. The class lists one line for each item, and its count feeds `devops_cli_roadmap_inbox_items`.

### The prompts state the no-file rule

`roadmap_refine_reply.md` and `roadmap_refine_proposal.md` state that an item whose whole work is commands that an agent runs, and that changes no file, returns `cannot_build` with its commands and no proposal. Refine then records the `agent` route and writes no proposal, so the item never goes Ready and the stage job never plans a pull request for it.

- Rejected: set Ready and let the stage job find no file. #4968 is Ready and no job delivers it (`docs/roadmap/implement.md:54`, `k8s/devops/cronjob-runner.yaml:49`).

### The rules version moves

`CONST_ROADMAP_REFINE_RULES_SINCE` becomes `2026-12-15T00:00:00Z`, and `docs/roadmap/refine.md:37` states the same value, which `test_prompts_and_docs_match_agent_live_proof_rules` checks (`tests/roadmap/refine/test_roadmap_refine_person_wait.py:721-739`). Each `cannot_build` wait that an older round wrote gets one new round.

## Risks / Trade-offs

- [A `cannot_build` item with a moving comment thread costs one comment read in each round] -> The count check reads no comment while the count is the recorded one, as the date wait does (`refine.py:4226-4252`), and one trusted reply ends the wait for good.
- [A model replies with one string where the list is asked, or with 11 commands] -> The JSON schema refuses it before the round writes anything, and the round is a job failure with the reply check, so no partial route is recorded.
- [A record value with a newline breaks a reader that assumed one line] -> One function reads the value, and the inbox and the comment call it; `git grep -n "AGENT_COMMAND" -- src/devops_cli` finds 5 lines: the definition (`store.py:216`) and the 4 readers (`refine.py:3930`, `refine.py:7185`, `refine.py:7200`, `inbox.py:682`).
- [The moved constant restarts waits that the new rules set only by their old comment time] -> The helper counts a missing version as older for these two steps only, and each restarted round records the new version, so the item gets one round.

## Migration Plan

No data migration. A record that the old code wrote holds one command, which `agent_commands` reads as a list of one, and the moved constant gives each old `cannot_build` wait one new round. A revert restores the single command field; a record that holds several commands then reads as one text and the next round rewrites it.

## Open Questions

None.
