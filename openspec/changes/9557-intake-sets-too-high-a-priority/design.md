# Design

## Context

Intake decides a candidate's Priority in `_priority` (`src/devops_cli/roadmap/intake/intake.py:1279`). A proposal with no evidence keeps the model's Priority, P0 included. A proposal with evidence goes to `_p0_refusal` (`:1267`), which needs a value that is in the text, from an author with write access or attached by the caller, and confirmed by GitHub. `Subject.trusted` (`:367`) is false for an issue with `source/agent`, so a refused model P0 falls to P1. `_priority_choice` (`:1112`) only normalizes `P0` and defaults an empty answer to P2. `_reason_lines` (`:1330`) writes the Priority line only for a priority other than P2 or a proposal with evidence. The module docstring (`intake.py:63-65`) and `docs/roadmap/intake.md:27` state the same rule, and both change with it.

`ModelProposal` (`src/devops_cli/roadmap/intake/intake_model.py:63`) holds the model's `priority` and `priority_reason`, and no fact that code can check against the text. `proposal_schema` (`:96`) lists the fixed fields `type`, `priority`, `value` and `effort` as enums. The criteria that the model reads are at `src/devops_cli/ai/tasks/roadmap_intake_system.md:23-41` and `docs/roadmap/intake.md:36-58`.

`devops roadmap eval intake` (`src/devops_cli/commands/roadmap_eval_intake.py:18`) scores only the duplicate judgement. `evaluate_labels` (`src/devops_cli/roadmap/jev_eval.py:178`) scores the model proposal before `_priority`, one total for each field. `intake_label_cases.json` holds 25 cases, and its longest body is 400 characters. `LabelCase` (`jev_eval.py:57`) requires the type, priority, Value and Effort that a person set.

`body_dependencies` (`src/devops_cli/roadmap/refine/refine.py:1641`) returns the issues that block the item: it drops a sentence that names an issue that waits for the item, by the rule `_NOT_A_BLOCKER_RE` (`:1685`). The criteria `blocks_p0` and `blocks_p1` need the other direction, the issues that the item blocks. So `body_dependencies` does not serve the blocker check: on the head, `body_dependencies` of `This item blocks #5161.` returns `[]`, and of `Depends on #5161.` returns `[5161]`. The check uses a new reader `body_blocks`, which shares the section, sentence and reference helpers of that parser, and `own_blockers` (`:1612`). GitHub holds no such link for a new candidate, which is not an issue yet, so the check cannot read the `blocking` list of GitHub. The priority label of an issue comes from `field_values` (`src/devops_cli/roadmap/stores/store.py:1074`). `refine.py` imports `intake.py` at module load (`refine.py:266`), so the new intake module imports the parser inside the function, not at module load.

The 13 devops-cli cases are in `/run/roadmap/work/github/issues/`, and their current labels are the corrected priorities. The snapshot gives the corrected priority only. The fixture holds the title and the body as filed: the implementation reads the oldest body version of each case (the oldest `userContentEdits` node of GitHub), because a current body holds job-record blocks and refine edits that intake did not see. The 4 homelab cases are not in the snapshot. The implementation reads their bodies and first priority label event from `dan-petty/homelab`, a private repository, and scrubs each body for the private data of rule 10 of `AGENTS.md` before the commit (`gitleaks`, a search for hostnames, addresses and device paths, and a replacement with `example.com`, RFC 5737 addresses or `<storage-node>`).

## Goals / Non-Goals

**Goals:**

- Compute the Priority from urgency facts that code checks against the title, the body and the blocked issue priority.
- Make a model P0 with confirmed evidence rank no lower than a model P0 with no evidence.
- Record the checked and refused facts in the reason comment.
- Measure the result on the 17 cases with a repeatable offline command.
- Make the CI and service-job criteria exact in the prompt and the page.

**Non-Goals:**

- Add a priority question to Jev. With Jev `on`, a proposal holds no urgency facts, so the priority is P2-Medium unless evidence is confirmed. The `on` mode stays behind its fit bar.
- Change the stage or implement selection, or the duplicate judgement.
- Change `intake_label_cases.json` or the Jev label comparison.
- Change a Priority that a person set on an existing item.

## Decisions

### The model returns urgency facts

`ModelProposal` gets `priority_facts`, a list of `ModelPriorityFact` objects with `criterion` and `quote`, before `priority`. The criterion keys and their Priority are one table in `src/devops_cli/roadmap/intake/priority.py`:

| Key | Priority |
| --- | --- |
| `user_facing_problem` | `P0-Critical` |
| `data_corruption` | `P0-Critical` |
| `slo_violation` | `P0-Critical` |
| `live_critical_security` | `P0-Critical` |
| `service_jobs_fail` | `P0-Critical` |
| `blocks_p0` | `P0-Critical` |
| `ci_fails` | `P0-Critical` |
| `ci_slow` | `P0-Critical` |
| `error_rate_degradation` | `P1-High` |
| `retries` | `P1-High` |
| `ai_spend` | `P1-High` |
| `blocks_p1` | `P1-High` |
| `live_high_security` | `P1-High` |

`proposal_schema` builds a nested `ModelPriorityFact` whose `criterion` is a `Literal` of the keys, and sets `priority_facts` to a required list of it. `ModelProposal` keeps a default empty list, but the schema that intake sends requires the key, so a model reply or a test reply that holds no `priority_facts` fails the schema. Each test fixture that builds a proposal for that schema holds `"priority_facts": []`: `DEFAULT_PROPOSAL` in `tests/support/roadmap_intake.py` and the `_PROPOSAL` dicts of `tests/research/test_sweep.py`, `tests/research/test_sweep_judge.py`, `tests/commands/test_survey_cmd.py`, `tests/review/test_review_intake_handoff.py` and `tests/roadmap/test_roadmap_duplicate_eval.py` (`PROPOSAL`) (tasks 1.4 and 1.5). `ModelPriorityFact` subclasses `StructuredReply`, as `ModelEvidence` does, so each of its keys is required in the JSON schema (the test `test_every_structured_reply_key_is_required` in `tests/ai/client/test_ai_client_structured.py` fails for a nested model that does not). `validate_proposal` copies the facts into `Proposal.facts`. `priority` stays the model's fallback Priority, and `priority_reason` stays its one-line reason.

### Code checks each fact against the title, the body and the blocked issue

`check_facts` in `priority.py` returns the passing facts and a refusal for each fact that fails:

- The criterion is not checked here. The reply schema limits `criterion` to the keys of the table (a `Literal`), so a reply with another key fails the schema and intake skips the candidate (the spec `roadmap-intake-reply-schema`). `check_facts` has no branch for an unknown key.
- The quote must be a non-empty substring of `f"{title}\n{body}"`. The check uses the full body, not the truncated request body. A quote that is absent is refused.
- A `blocks_p0` or `blocks_p1` fact must name an issue that the item blocks, under a Dependencies heading. `body_blocks(body)` gives the references, and `own_blockers` keeps the numbers of this repository. The check reads each number in `store.issues()` and its priority with `field_values(issue.labels, {})["priority"]`. A fact is accepted only when that priority is the same as or higher than the fact's Priority. A missing issue, a missing label or a lower priority refuses the fact. An issue that blocks the item (`Depends on #N`, `Blocked by #N`) is not a blocked issue and does not pass.

`body_blocks` is a new function next to `body_dependencies`. It reads the same Dependencies section, and it returns the references of each sentence that says that the item blocks them: a sentence with `this item blocks` or one that starts with `Blocks`, and a sentence of the form `#N needs this item`, `#N waits for this item`, `#N depends on this item`, `#N comes after this item` or `#N is blocked by this item`. A qualified reference of another repository is not read, because the check reads the priority of an issue of this repository only. The reverse-link sentences that `body_dependencies` skips (`_NOT_A_BLOCKER_RE`) are among the sentences that `body_blocks` reads. A sentence that starts with `Blocks` is read by `body_blocks` and, on the head, also by `body_dependencies` (`Blocks #5161.` returns `[5161]`). The change does not touch that behavior of `body_dependencies`.

The check runs once in `_priority`, which already holds the `store` and the `subject`. It makes no model call and no write.

### Code computes the Priority from the passing facts

`compute_priority` applies one order:

1. A passing P0 fact gives `P0-Critical`.
2. Otherwise, confirmed evidence gives `P0-Critical`.
3. Otherwise, a passing P1 fact gives `P1-High`.
4. Otherwise, a model `P0-Critical` gives `P1-High` and records the cap.
5. Otherwise, a model `P1-High` gives `P2-Medium` and records the cap.
6. Otherwise, the model's `P2-Medium` or `P3-Low` stands.

The Priority is the highest of the passing P0 fact, the confirmed evidence (P0) and the passing P1 fact. Steps 1 and 2 run before step 3, so a P1 fact that passes beside confirmed evidence gives P0, as the evidence alone does. Thus a fact that adds support never lowers a Priority. Steps 4 and 5 run only when steps 1 to 3 give nothing. Evidence on an item that no agent filed still needs write access, so that item keeps its P1 cap when the model proposed P0. The cap at step 4 meets the acceptance criterion: a model P0 with no checked P0 fact and no confirmed evidence gets P1.

The cap applies to the model's own proposal. A model P1 with no fact gives P2 at step 5, also when its evidence is refused. So the cases of `design.md` and the spec that expect `P1-High` for refused evidence (an outsider, or a value that is not in the text) hold a model `P0-Critical` proposal. The shared fixture `REGRESSION` in `tests/support/roadmap_intake.py` proposes `P1-High` and no fact, so task 2.4 changes it to `P0-Critical`: a model that cites a regression commit proposes P0, and code decides.

### Confirmed evidence on an agent-filed item needs no trust test

Issue #9557 asks for parity on an agent-filed item only. The check `store.evidence_holds` is weak for a failed run: it confirms any failed run of this repository, so an outsider can quote a real run ID and get P0. Thus the write-access test stays for an item that no agent filed.

`Subject.trusted` becomes `Subject.evidence_trusted`: true when `Subject.agent` is true, or when the author association is in `CONST_ROADMAP_TRUSTED_AUTHORS`. The `source/agent` label no longer makes it false. `_p0_refusal` keeps the verbatim test and `store.evidence_holds`, and tests `evidence_trusted` where it tested `trusted`. The caller's attached evidence still passes the verbatim test, as before. `MESSAGES.roadmap.intake_why_untrusted` stays for the item that no agent filed.

The text of `MESSAGES.roadmap.intake_p0_granted` says "from a trusted source". That text is false for an agent-filed item whose author association is not trusted. The new text is: "P0: the {kind} {value} is evidence GitHub confirms, in the text of an agent-filed item or from an author with write access." A test reads the message and checks that it holds no "trusted source".

The test `test_a_valid_citation_needs_a_trusted_author_and_must_be_in_the_candidates_text` (`tests/roadmap/intake/test_roadmap_intake_evidence.py`) keeps its outsider case: an outsider with a confirmed commit in the text, on an item with no `source/agent` label, gets `P1-High` with the `intake_why_untrusted` reason. A new test adds the agent case: an item with `source/agent` and a confirmed commit in the text gets `P0-Critical`, and a value that is not in the text still gets `P1-High`.

### The reason line names the checked and refused facts

`_priority` returns a reason by one rule. When the proposal names a fact, the reason holds one line for each checked fact with its quote, one line for each refused fact with its reason, then the P0 grant or cap text, and it drops the model's `priority_reason`. When the proposal names no fact, the reason keeps the model's `priority_reason`, then the P0 grant or cap text. `_line` truncates the line to `DEFAULT_ROADMAP_INTAKE_REASON_CHARS`. `_reason_lines` writes the Priority line when the final Priority is not P2, when the proposal cites evidence, when the proposal names a fact, or when the model proposed P0 or P1 and code capped it. Thus a lowered P2 still records the refused fact, and a refused fact never repeats the model's wrong reason such as "which is a CI failure", because that reason is dropped when the proposal names a fact. A test of task 3.1 uses a reason of the #9476 kind.

The live requirement "Contract check of intake comment against body" stays true: no non-duplicate line of the reason comment repeats an `#N` that the candidate body holds. A quote or a refusal reason can hold such a number (a blocker quote is a sentence such as `This item blocks #5161.`). So each line shows a quote with every issue reference of the body (`issue_references` of the body) replaced by `an issue`, and a refusal reason of a blocker fact names the criterion and no issue number. The line also holds no label value (`P0-Critical`, `P1-High`), so the grant line keeps `P0` once.

### The 17 cases and their model replies

The fixture holds these cases. The recorded Priority of each case is the first `priority/*` label event, and the implementation reads that event from GitHub. The table gives the expected value. For #9555 the first event is `p1-high`, then `p2-medium`, so the table shows P1-High. A mismatch is recorded as the event shows.

| Repository | Number | Recorded | Corrected |
| --- | --- | --- | --- |
| dan-petty/devops-cli | 9476 | P0-Critical | P2-Medium |
| dan-petty/homelab | 1325 | P0-Critical | P1-High |
| dan-petty/homelab | 1335 | P0-Critical | P2-Medium |
| dan-petty/homelab | 1341 | P0-Critical | P1-High |
| dan-petty/devops-cli | 9548 | P0-Critical | P2-Medium |
| dan-petty/devops-cli | 9555 | P1-High | P2-Medium |
| dan-petty/devops-cli | 9537 | P1-High | P3-Low |
| dan-petty/devops-cli | 9556 | P1-High | P2-Medium |
| dan-petty/devops-cli | 9518 | P1-High | P2-Medium |
| dan-petty/devops-cli | 9519 | P1-High | P2-Medium |
| dan-petty/devops-cli | 9536 | P1-High | P2-Medium |
| dan-petty/devops-cli | 9554 | P1-High | P2-Medium |
| dan-petty/devops-cli | 9486 | P1-High | P0-Critical |
| dan-petty/homelab | 1318 | P1-High | P0-Critical |
| dan-petty/devops-cli | 9468 | P0-Critical | P0-Critical |
| dan-petty/devops-cli | 9478 | P0-Critical | P0-Critical |
| dan-petty/devops-cli | 9502 | P0-Critical | P0-Critical |

The model reply of each case is the reply that the corrected prompt should give, not a recorded live reply:

- A lowered case with a P2 or P3 correction has `model_priority` equal to the corrected Priority and no fact. The corrected prompt names no fact for a manual check, a release gap, a designed preemption, a working fallback, a never-worked source, a P2 blocker or a latent risk.
- homelab#1325 and homelab#1341 have `model_priority` `P1-High` and one P1 fact. The quote is the sentence that the correction comment cites, checked as a substring of the body.
- #9486 and homelab#1318 have `model_priority` `P0-Critical` and one `service_jobs_fail` fact with a quote from the body. The fixture also holds the evidence that GitHub confirms, and the case holds `model_evidence` for the evidence path.
- #9468, #9478 and #9502 have `model_priority` `P0-Critical` and one `service_jobs_fail` fact with a quote from the body.
- #9518 and #9519 hold #5161 at P2 in `blocked_priorities`, and their model reply names a `blocks_p1` fact with a quote. The body has no Dependencies heading, so the check refuses the fact and the run stays P2.

`blocked_priorities` is a list of `{"number": <n>, "priority": <label>}`. `confirmed_evidence` is a list of `{"kind": <kind>, "value": <value>}`. `model_evidence` is one such object or null.

### The evaluation seeds the GitHub reads

`src/devops_cli/roadmap/priority_eval.py` holds `PriorityCase` with `extra="forbid"`, `PriorityRoadmap`, `load_priority_cases`, `evaluate_priorities` and the report. `PriorityRoadmap` answers `IntakeReads`:

- `issues()` returns one open `IssueRecord` for each entry of `blocked_priorities`, with its priority label.
- `evidence_holds()` is true when the evidence is in `confirmed_evidence`.
- `repository_file()` returns the checkout's `.github/labels.yml`.
- `closures()`, `comments_on()`, `fixed_before()` and `pull_paths()` are empty.

`evaluate_priorities` is built on `pydantic_evals`, as `duplicate_eval.evaluate_duplicates` is: it builds a `Dataset` of one `Case` for each fixture case (input: the case name, expected output: the corrected Priority) with the `EqualsExpected` evaluator, and runs `dataset.evaluate_sync` with `max_concurrency=1`. The task of the dataset plans the case as `NewCandidate(title, body, filed_by=Filer.AGENT)` with `plan_intake` and returns `decision.priority`. A case whose task raises (a failed model call) is in `report.failures`, and the result of that case has no run Priority. The result records the case name `f"{repository}#{number}"`, the recorded Priority, the corrected Priority and the run Priority. The run uses the `SameVector` embedder from `duplicate_eval`, so it sends no embedding request. The seeded roadmap sends no GitHub request.

`intake_cmd` gets `--priority`. With it, the command loads the fixture, builds `GatewayIntakeModel` with `SameVector`, runs `evaluate_priorities`, prints the report, and exits 1 when the pass bar fails or when the model call of any case fails (the failure count is in the report, as in the duplicate evaluation). Without it, the command runs the duplicate evaluation as today. `--dry-run --priority` makes no model call and no request: `render_priority_dry_run` lists each case and the one `intake` call that a run makes for it, as `render_duplicate_dry_run` does, and the command exits 0.

### The prompt and page make the criteria exact

The prompt replaces the priority list at `roadmap_intake_system.md:23-41` with the fact list and the three definitions:

- `ci_fails`: a required check fails on `main` or on a pull request.
- `ci_slow`: a required check averages more than 6 minutes, the 5 minute limit and the 1 minute tolerance of rule 5 in `AGENTS.md`. One slow run is not an average. This key keeps the slow-CI half of the live P0 criterion ("It causes CI to fail or be very slow"), so a slow check can still get a passing P0 fact.
- `service_jobs_fail`: a Service job or a production CronJob does not do its task. An audit job that reports a finding is not a failed job.

The prompt adds the four counterexamples: a latent risk is not live, a feature that never worked is not a regression, the severity of an incident does not move to its fix item, and a working fallback is not a degradation. The page's Priority criteria section gets the same rule, the same definitions and the same counterexamples. The page's Jev section says that a Jev proposal holds no urgency facts, so its Priority is P2 unless evidence is confirmed.

## Rejected alternatives

- **Keep the model priority label only.** The sample has 12 lowered P0 or P1 items, and no code compares the reason line with the body. #9476 calls a manual after-merge check a CI failure, and #9555 calls the time between two releases a 26-hour outage. A label alone gives no quote to check.
- **Trust the model's blocker claim.** #9518 and #9519 name #5161 as a P1 blocker, but #5161 holds `priority/p2-medium` in `/run/roadmap/work/github/issues/5161.json`, and neither body holds a `Dependencies` heading (`grep -i dependencies` finds none). The model guessed.
- **Keep the agent trust cap.** #9486 cites the regression commit 45eb67e2c, and the intake reason says "the author has no write access". The current code caps it at P1, and an agent raised it to P0. The cap makes the proposal with more support rank lower.
- **Drop the trust test for every item.** An outsider could then quote any real failed run of this repository and get P0 where today the item gets P1. The issue asks for parity on an agent-filed item only.
- **Reuse `body_dependencies` for the blocked issue.** It reads the other direction. `This item blocks #5161.` gives no reference, so a true fact is refused, and `Depends on #5161.` gives `[5161]`, so an item that waits for a P1 issue passes `blocks_p1`.
- **Extend `intake_label_cases.json`.** `LabelCase` (`jev_eval.py:57`) requires the type, priority, Value and Effort that a person set on a closed issue, and the longest body is 400 characters. A quote check can refuse a correct quote from a 400-character excerpt.
- **Use a keyword parser.** The sample's wrong facts are paraphrases: #9555 counts the time between releases as an outage, and #9537 counts a designed preemption as a failure. A keyword parser cannot tell a latent risk from a live failure.
- **Remove the broad P0 criteria.** #9468, #9478 and #9502 are real service-job failures and stay P0. The exact definitions keep them and refuse the broad uses.

## Risks / Trade-offs

- **A model returns no fact for a real P0.** The priority falls to P2 unless evidence is confirmed. The post-merge evaluation measures the rate on the 17 cases, and a person can raise the label.
- **A quote has different white space or Markdown.** The check is exact, so the fact is refused. The prompt asks for a character-for-character copy, and the evaluation shows the rate.
- **A body uses another dependency heading.** The check reads the same Dependencies heading as the stage and implement jobs, so the priority check and the jobs agree.
- **The homelab data is not in the snapshot.** The implementation reads it from GitHub. A recorded Priority that differs from the table is recorded as the event shows.
- **A homelab body holds private data.** The repository is private and the fixture is a public file. Task 5.2 scrubs each body, and a test of task 5.1 fails on a private address. A replacement can change a quote, so the implementation compares each quote with the scrubbed body.
- **The live model may answer other facts than the fixture.** The fixture's reply is the reply that the corrected prompt should give. The post-merge check runs the live model.

## Migration Plan

No data migration. The next intake run sends the new prompt and schema, and each new candidate gets a Priority from the checked facts. An existing item keeps its label; a person can correct it. The evaluation is offline and writes nothing. The Service needs no setting change.

## Open Questions

None. The 4 homelab bodies (scrubbed) and the first label events are read at implementation time, and the corrected priorities come from the issue body. The fixture's model reply is constructed from the correction comments and the corrected priorities, not from a live run of the corrected prompt; the post-merge check is the live run.
