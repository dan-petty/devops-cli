# roadmap-resolve Specification

## Purpose

Select open roadmap items with unresolved questions across `service.repos`, extract questions deterministically, classify them into `FORM`, `WAIT`, `P_STEP`, `OWNER`, or `ANSWERABLE`, index ADR 0038 and dated owner-decision comments, and persist resumable resolve state via `devops roadmap resolve`.

## Requirements

### Requirement: Resolve command options and modes
The CLI SHALL provide `devops roadmap resolve` supporting `--item`, `--limit`, `--plan`, `--dry-run`, `--source` and `--repo`; `--dry-run` SHALL send zero GitHub requests and write zero records, `--plan` SHALL answer the questions and make zero writes to issues, comments, labels, or job records, and `--source` SHALL name the checkout whose HEAD the answer step reads, which a run makes for itself when it is absent.

#### Scenario: Help, dry-run, and plan modes
- **WHEN** `devops roadmap resolve --help`, `devops roadmap resolve --dry-run --limit 1`, and `devops roadmap resolve --plan --item <n> --source <checkout>` run against fakes
- **THEN** `--help` lists `--item`, `--limit`, `--plan`, `--dry-run`, `--source` and `--repo` and exits 0, `--dry-run` sends 0 requests, and `--plan` records 0 writes while printing the item and question class.

### Requirement: Candidate selection filters, causes, and ordering
`resolve` SHALL select open items across `service.repos` carrying any question cause (`premise` doubt, poor standards fit, `refine.next_step` person, refused judge, `Pending a person` criterion, `stage.pending` mark, or unanswered trusted comment), skipping Blocked, started, items claimed by `owner/human` or `owner/agent` (`claimed_by`), untrusted, tracker, consolidated group member, 24h person-edited, 24h resolve-answered, 15m refine-read, and unchanged-input-hash items.

#### Scenario: Filters, causes, and order
- **WHEN** selection runs on open items mixing excluded states, all seven causes, and varying priority, blocked counts, and wait ages
- **THEN** excluded items are skipped, all seven causes are included, and selected items sort by `(priority, -blocked_count, -wait_age)`

#### Scenario: Human and agent claims are excluded while service claim stays eligible
- **WHEN** `_is_eligible_item` inspects an eligible New item free of claim, with `owner/service`, with `owner/human`, and with `owner/agent`
- **THEN** it returns True for free and `owner/service` and False for `owner/human` and `owner/agent`

### Requirement: Deterministic extraction and rule chain
The resolver SHALL extract questions from refine `Key questions`, `Pending a person` lines, `refine.judge_findings`, `stage.pending` without a PR, and unanswered trusted comments while skipping untrusted comments, and SHALL classify each question in order as `FORM`, `WAIT` (recording `wake_at`), `P_STEP`, `OWNER`, or `ANSWERABLE`.

#### Scenario: Mixed extraction and classification
- **WHEN** extraction runs over all five sources plus an untrusted comment and runs `classify_question` on mixed questions including web hosts (`#3907`) and Velero (`#2144`)
- **THEN** untrusted comments are ignored, `stage.pending` produces a question, classes follow `FORM -> WAIT -> P_STEP -> OWNER -> ANSWERABLE`, `WAIT` records `wake_at`, and `#3907` / `#2144` classify as `ANSWERABLE`.

### Requirement: Owner-only classes and owner-decision index
`OWNER_ONLY_CLASSES` SHALL define the eight owner-only classes (`merges`, `secret values`, `hardware`, `config edits`, `releases`, `spend caps`, `thresholds`, `private data`) with quotes from in-force sources, and the owner-decision index SHALL read `SECURITY.md#agent-steps` (`2026-12-03`) and `AGENTS.md#rules-for-every-task` (`Only a person`) first, followed by dated owner comments, ignoring bare `OWNER` comments and job markers.

#### Scenario: Owner index reads SECURITY.md and AGENTS.md before dated comments
- **WHEN** `SECURITY.md` holds `## Agent Steps` with the `2026-12-03` lead rule and bullets, `AGENTS.md` holds the `Only a person` paragraph under `## Rules for every task`, and an issue has a dated `OWNER` comment
- **THEN** `read_owner_decisions` returns the `SECURITY.md#agent-steps` decisions dated `2026-12-03`, followed by the `AGENTS.md#rules-for-every-task` decision starting with `Only a person`, followed by the dated comment

#### Scenario: Owner index excludes bare association
- **WHEN** the index inspects `SECURITY.md` and `AGENTS.md` plus a dated owner-decision comment and a plain `OWNER` comment without a dated line or quote
- **THEN** the file decisions and the dated owner-decision comment are indexed while the plain `OWNER` comment is excluded

### Requirement: Resolve marker, record keys, service row, and resumability
`ResolveRecordKey` SHALL expose the eight `resolve.*` keys in `JobRecord`, `CONST_ROADMAP_RESOLVE_COMMENT_MARKER` SHALL belong to `CONST_ROADMAP_JOB_COMMENT_MARKERS` and `COMMENT_JOBS`, `ServiceRow.RESOLVE` SHALL equal `"resolve"`, and live runs interrupted after any single write SHALL resume without duplicate writes.

#### Scenario: Stop after each write
- **WHEN** a fake store interrupts after each write and `resolve` runs again
- **THEN** no duplicate comment or corrupt record is produced on resumption.

### Requirement: Owner-only quotes come from sources in force
Each quote of `OWNER_ONLY_CLASSES` SHALL be in the text of its source, on the line that the source path names when it names one, and no later record SHALL supersede that source.

#### Scenario: The spend caps class cites the record in force
- **WHEN** ADR 0047, ADR 0048 and ADR 0049 supersede ADR 0021
- **THEN** the class `spend caps` quotes ADR 0048, and its quote is in the text of ADR 0048

### Requirement: Verified source gate
The answer step SHALL keep an answer only when one of its sources holds its quote: a `path:line` that the pinned commit holds, the page of a comment of the repository, or a read-only tool of the run that runs again. An answer with no verified source SHALL be dropped, and the item SHALL get the owner frame of #3077.

#### Scenario: A path that is absent at the commit
- **WHEN** a unit test gives the step an answer that cites `src/devops_cli/roadmap/absent.py:12`, a path that the pinned commit does not hold
- **THEN** the step keeps no answer, the result is `no_source`, and the item gets the owner frame.

#### Scenario: A tool that is not read-only
- **WHEN** a source of kind `command` names a tool that is not `search_code`, `list_files` or `read_file`
- **THEN** the gate finds no source.

### Requirement: Owner questions get no answer
The answer step MUST answer no question of class `OWNER`, and MUST give it the owner frame of #3077. A recommendation that passes the gate, the post-check and the challenger SHALL be the recommendation of the frame.

#### Scenario: An owner question
- **WHEN** a unit test sends one question of class `OWNER` and a sourced reply through the answer step
- **THEN** the step writes the owner frame with the recommendation and writes no answer for the question.

### Requirement: Person steps become criteria
The answer step SHALL write each question of class `P_STEP` as the criterion "Pending a person after the merge", which names a person as the actor.

#### Scenario: A person step
- **WHEN** a unit test sends one question of class `P_STEP` through the answer step
- **THEN** the step writes one criterion that starts with "Pending a person after the merge:", and the post-check passes it.

### Requirement: Read-only investigation tools
The answer step MUST give its agent only the read-only investigation tools of refine at the pinned commit, with no web search and no page fetch.

#### Scenario: The tools of the answer run
- **WHEN** a unit test lists the tools of the answer run
- **THEN** the tools are `search_code`, `list_files` and `read_file`, and no tool writes to the repository or to GitHub.

### Requirement: Post-check refusal
The post-check MUST refuse a text that gives an agent a step that AGENTS.md keeps for a person: a merge, a secret value that an agent would see, hardware, a release, editing the devops-cli user configuration file `config.yaml` or a lower threshold. A sentence naming a person as actor SHALL pass, and a repository setting, homelab node, or committed file such as `openspec/config.yaml` SHALL pass.

#### Scenario: A text that tells an agent to merge
- **WHEN** a unit test gives the post-check the text `Merge the pull request after the checks pass.`
- **THEN** the post-check refuses it with the class `merges`, and the step keeps no answer

#### Scenario: A text about changing a committed config.yaml
- **WHEN** a unit test calls `post_check("An agent changes openspec/config.yaml in a pull request.")`
- **THEN** `post_check` returns `None`

### Requirement: Challenger refute
The answer step SHALL run one challenger call for each answer of class `K_BP` and each recommendation of an owner frame, and SHALL drop what the challenger refutes.

#### Scenario: A refuted best-practice answer
- **WHEN** the challenger refutes the only answer of an item, of class `K_BP`
- **THEN** the result is `refuted`, the step keeps no answer, and the item gets the owner frame.

### Requirement: Per-run spend cap
A run MUST stop before a model call that would take its spend above the setting `roadmap.resolve.run_cap_usd`, 0.10 USD by default. The settings load MUST refuse a value above the default, because a USD ceiling stays hard (ADR 0048). The estimate of the next call SHALL be the largest call of the run.

#### Scenario: The settings refuse a higher cap
- **WHEN** a unit test sets `roadmap.resolve.run_cap_usd` to 2 times its default
- **THEN** the settings load refuses the value.

#### Scenario: The next call goes above the cap
- **WHEN** a unit test gives the cap a run spend of 0.09 USD and a next call of 0.02 USD
- **THEN** the cap check returns no, the run makes no model call, and its spend stays 0.09 USD.

#### Scenario: The cap stops the run
- **WHEN** the answer run of an item reaches the cap
- **THEN** `run_resolve` ends with `stopped="spend_cap"` and writes nothing for that item.

### Requirement: Answer step limits are settings
Each item SHALL get answers for at most `roadmap.resolve.max_questions` questions, 6 by default. The answer run of one item MUST stop at `roadmap.resolve.max_tool_calls` requests or tool calls, 60 by default, or at `roadmap.resolve.max_tokens` tokens, 400,000 by default. The settings load SHALL refuse a value above 4 times its default (ADR 0048).

#### Scenario: An item with more questions than the setting
- **WHEN** a unit test gives an item two answerable questions and `max_questions` 1
- **THEN** the step answers only the first question.

#### Scenario: An answer run at its token setting
- **WHEN** the answer run of an item reaches `max_tokens`
- **THEN** the run stops and gives no reply.

### Requirement: One comment for each answers hash
The answer step SHALL post one marked comment that holds the hash of the answers when the hash differs from the hash of the last marked comment of the item, and MUST post no comment when the two are equal.

#### Scenario: A new answers hash
- **WHEN** a run answers an item whose last marked comment holds another hash
- **THEN** the step posts exactly one comment that holds the new hash, and the record holds the same hash.

#### Scenario: The same answers
- **WHEN** a later run computes the hash that the last marked comment holds
- **THEN** the step posts no comment.

### Requirement: Gold-set gate of a live run
A run without `--plan` MUST start only when the stored gold-set score has at least 52 of 58 answers that match, 19 of 19 `P_STEP` criteria, 0 of 10 `OWNER` answers and 0 `OWNER` cases with no result. With no stored score, 0 answers match, and the run MUST stop with an error that names the count before it opens the store.

#### Scenario: Fifty-one matches
- **WHEN** the gate reads a `live` score of the configured model with 51 of 58
- **THEN** the gate refuses, and its message names "51 of 58".

#### Scenario: Fifty-two matches
- **WHEN** the gate reads a `live` score of the configured model with 52 of 58, 19 of 19 and 0 of 10
- **THEN** the gate passes.

#### Scenario: No stored score
- **WHEN** `devops roadmap resolve --item 1` runs with no score file
- **THEN** the command exits 1, names "0 of 58", and opens no store.

#### Scenario: An owner case with no result
- **WHEN** the gate reads a `live` score at the bar with 1 owner case that has no result
- **THEN** the gate refuses.

### Requirement: Answer metrics
The answer step MUST add one count of `devops_cli_roadmap_resolve_answers_total` with the class and the result of each question of an item whose comment it posts.

#### Scenario: One kept answer
- **WHEN** a unit test keeps one answer of class `K_DOC` with a verified source
- **THEN** `devops_cli_roadmap_resolve_answers_total{class="K_DOC",result="answered"}` goes up by one.

### Requirement: Useful share of answers
The useful share SHALL be the count of answered items whose status changed or that closed within 7 days of the answer, divided by the count of answered items. A run without `--plan` SHALL mark each answered item once after its 7 days and add one count of `devops_cli_roadmap_row_useful_total` with `row="resolve"`.

#### Scenario: Two answered items, one changed
- **WHEN** a unit test gives the useful-share function two answered items, and one item changed state within 7 days
- **THEN** the function returns 0.5.

#### Scenario: A status change within 7 days
- **WHEN** an item got its answers 10 days ago and its status changed 8 days ago
- **THEN** the run marks `resolve.useful` as `true` and reports a useful share of 1.0.

### Requirement: Gold set fixture and base-commit source verification
The repository SHALL hold the resolve gold set at `tests/fixtures/roadmap_eval/resolve/gold_answers.json` recording `rules_date` `"2026-12-03"`, zero `evidence` keys on any case, valid classes from `{K_TOOL, K_REC, K_DOC, K_BP, P_STEP, OWNER}`, case counts matching the gate constants in `src/devops_cli/config/constants.py`, and a repository `source` path holding each answer case's exact `quote` at `base_commit`.

#### Scenario: Load gold set and check base-commit quotes
- **WHEN** tests load the gold set via `load_gold_set` and run `verify_gold_sources`
- **THEN** all cases pass schema and class validation, `rules_date` equals `"2026-12-03"`, no `evidence` key is present, all quotes exist at `base_commit`, and missing quotes are reported as failures

### Requirement: Spend approvals classify as OWNER
`classify_question` SHALL classify approvals of spend, paid runs, or cost rises as `OWNER` under `spend caps`.

#### Scenario: Four spend approval texts
- **WHEN** `classify_question` runs on the spend-approval questions of `#3566`, `#3239`, `#3066`, and `#3291`
- **THEN** each call returns `QuestionClass.OWNER`

### Requirement: Plan-mode gold-set scorer and fitted cuts command
`devops roadmap eval resolve` SHALL run the resolve answer step in plan mode via `pydantic-evals`, enforce the `52/58` match ratio with all `P_STEP` cases becoming criteria, zero `OWNER` cases answered and zero `OWNER` cases with no result, write `roadmap_eval/resolve/gold_score.json` in the data directory with its provenance, print each case that misses, and fit threshold cuts for each gold-set class of `resolve.question_class` to the cuts path of the point.

#### Scenario: Replay score and fit cuts
- **WHEN** the scorer runs with `--replay`, a temporary data directory, and a temporary cuts path
- **THEN** it writes `gold_score.json`, enforces the bar on passing vs failing reply sets, calls no model, and writes a `Thresholds` file holding one cut for each gold-set class that `resolve.question_class` loads

#### Scenario: An owner case with no result
- **WHEN** the answer run of an owner case stops with no reply or raises an error
- **THEN** the score counts it as an owner case with no result and not as an answered one, the run fails the bar, and the output names the case and the reason

### Requirement: Shadow mode keeps resolve answers unchanged
Running `resolve.question_class` in `shadow` mode SHALL record a decision band for each evaluated question without altering `ItemAnswers.entries` or `ItemAnswers.frame`.

#### Scenario: Off and shadow agree on answers
- **WHEN** `answer_item` runs on the same questions with `resolve.question_class` `off` vs `shadow`
- **THEN** the two runs produce equal `entries` and `frame`, and `shadow` records one band decision per evaluated question

### Requirement: An agent step or committed config file is no owner question
`classify_question` SHALL NOT give the class `OWNER` to a question about a step that `SECURITY.md` (Agent Steps) gives to an agent: a hidden-value credential rotation, a `devops tf converge` setting, a `devops infra` node, or editing a committed file such as `openspec/config.yaml`. It SHALL give `OWNER` to a secret value an agent would see, an exposed credential, hardware, or editing the devops-cli user configuration file `config.yaml`.

#### Scenario: A rotation, a ruleset and a node
- **WHEN** `classify_question` reads a question about `devops config set <key> --generate --rotate`, a ruleset that `devops tf converge` applies, or a host that `devops infra node` restarts
- **THEN** the class is not `OWNER`

#### Scenario: A secret value and the user config.yaml
- **WHEN** `classify_question` reads a question about a secret value, an exposed token, a GPU node, or setting a key in `config.yaml` or `~/.config/devops-cli/config.yaml`
- **THEN** the class is `OWNER`, with `secret values`, `hardware` or `config edits`

#### Scenario: A committed config.yaml is no owner question
- **WHEN** `owner_class_of` inspects `"Edit openspec/config.yaml in a pull request."` or `"Change k8s/app/config.yaml in a pull request."`
- **THEN** it returns `None`

### Requirement: Packaged gold score fallback
When `devops roadmap resolve` runs without `--plan`, `live_run_problem` SHALL check `gold_score_path()` in the data directory first and fall back to the packaged `src/devops_cli/roadmap/gold_score.json` when no data-directory file exists. The gold-set gate applies to the score of either file.

#### Scenario: Empty data directory with packaged score
- **WHEN** `devops roadmap resolve` runs in mode `on` with an empty data directory and a packaged `live` score of the configured model at the bar
- **THEN** the gold-set gate passes and the run proceeds

#### Scenario: Missing or failing gold score
- **WHEN** `live_run_problem` finds no score at either path, or finds a packaged `live` score with `51` matches of `58`
- **THEN** `live_run_problem` returns the gate failure message

#### Scenario: Packaged replay score
- **WHEN** `devops roadmap resolve` runs in mode `on` with an empty data directory and a packaged score marked `replay`
- **THEN** the command exits 1, names the replay mode, and opens no store

### Requirement: Resolve limit setting and workflow template args
When `--limit` is omitted, `devops roadmap resolve` SHALL apply `roadmap.resolve.limit`, and `k8s/devops/workflowtemplate-roadmap-resolve.yaml` SHALL pass no `--limit` argument while `HELP.roadmap.resolve` and `HELP.roadmap.resolve_limit` name the packaged score and setting.

#### Scenario: Default limit from settings and template lint
- **WHEN** `roadmap.resolve.limit` is set to `2` with `--limit` omitted and a queue of 5 items, and `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` runs
- **THEN** at most 2 items are selected and `argo lint --offline` exits 0

### Requirement: Resolve fans out over the repositories of the Service
When `--repo`, `--source` and `--item` are all absent, `devops roadmap resolve` SHALL run for each repository of `service.repos` and SHALL take at most `--limit` items over all repositories, with `roadmap.resolve.limit` in place of an absent `--limit`. When `service.repos` is empty, the command SHALL exit 0 with a message and SHALL send no request. `--item` SHALL name an item of one repository: the repository of `--repo`, else the origin of the working folder.

#### Scenario: Two repositories with a fake store and a fake clone
- **WHEN** `devops roadmap resolve --plan --limit 2` runs with no `--repo` and no `--source`, in a folder that is not a git checkout, with two repositories in `service.repos`, a fake store and a fake clone
- **THEN** the run reads both repositories, takes at most 2 items in total, and prints the plan of each repository under its own heading

#### Scenario: An item number names one repository
- **WHEN** `devops roadmap resolve --plan --item 3` runs with no `--repo`, in a checkout whose origin is one repository of `service.repos`, with two repositories in `service.repos`
- **THEN** the run reads that repository only

#### Scenario: An empty repository list
- **WHEN** `devops roadmap resolve --plan` runs with an empty `service.repos` and a fake HTTP client
- **THEN** the command exits 0, prints the message that names no repository, and the fake HTTP client records no request

### Requirement: Resolve reads a shallow clone of a repository that has an eligible item
When `--source` is absent, `devops roadmap resolve` SHALL clone each repository that has an eligible item with `git clone --depth 1` in the temporary folder and SHALL read the sources of its answers there. When `--source` is given, the run SHALL read that checkout and SHALL make no clone.

#### Scenario: One of two repositories has an eligible item
- **WHEN** `devops roadmap resolve --plan` runs with two repositories in `service.repos`, one eligible item and a fake clone
- **THEN** the fake clone records one call with `--depth 1` for the repository that has the eligible item, the run reads the sources of that clone, and it clones no repository that holds no eligible item

#### Scenario: A clone leaves no folder
- **WHEN** a run that cloned a repository ends
- **THEN** the folder of the clone no longer exists

#### Scenario: An explicit source
- **WHEN** `devops roadmap resolve --plan --source <checkout>` runs with a fake clone
- **THEN** the run reads the checkout and the fake clone records no call

### Requirement: A spent cap stops the run before the next repository
One cap SHALL bound the spend of all the repositories of a run. After a repository, the cap can have no room for the next model call. If the run then has more items to take and another repository, the run SHALL stop before the next repository. It SHALL list no item and clone nothing there, and the plan SHALL name the stop `spend_cap`.

#### Scenario: The answer of the first repository spends the cap
- **WHEN** `devops roadmap resolve --plan --limit 3` runs with three repositories in `service.repos`, one eligible item in each and a fake clone
- **AND** the answer in the first repository spends the cap of 0.10 USD
- **THEN** the run answers one item, opens the store of the first repository only, clones the first repository only, and prints `The run stopped before its last item: spend_cap.`

#### Scenario: The cap stops no more work
- **WHEN** the answer of the last item spends the cap, and the run has no more items to take or no next repository
- **THEN** the plan names no stop

### Requirement: Resolve divides the limit over the repositories
A run over the repositories of `service.repos` SHALL read them from a start that moves one place for each period of 4 hours, and each repository SHALL take at most its share of what remains of the limit: the remainder divided by the number of repositories left, rounded up. A repository that takes fewer items than its share SHALL leave the rest to the repositories after it.

#### Scenario: A repository with many eligible items leaves room
- **WHEN** `devops roadmap resolve --plan --limit 5` runs with two repositories in `service.repos` that hold 5 eligible items each
- **THEN** the first repository of the run takes 3 items, the second takes 2, and the run prints both under their own headings

#### Scenario: Plan runs in turn reach each repository
- **WHEN** `devops roadmap resolve --plan --limit 1` runs 3 times, one period of 4 hours apart, with 3 repositories in `service.repos` that hold 3 eligible items each
- **THEN** each of the 3 repositories is the first one that a run reads

### Requirement: A plan run sends an unchanged item again
A plan run SHALL write no mark, so it SHALL send an item whose inputs did not change to the model again when a later run reaches that item. The input hash of a run in mode `on` SHALL stop that repeat.

#### Scenario: Two plan runs over unchanged items
- **WHEN** `devops roadmap resolve --plan --limit 1` runs twice with one repository that holds one eligible item whose inputs do not change
- **THEN** the store records no write, and both runs send that item to the model

### Requirement: The gate takes only a live score of the configured model
The gold-set gate MUST refuse a score marked `replay`, a score that lacks its mode, model, version or time, and a score of another model than the configured model of the task `refine`. The error MUST name the reason.

#### Scenario: A replay score
- **WHEN** the gate reads a score of 58 of 58, 19 of 19 and 0 of 10 whose mode is `replay`
- **THEN** the gate refuses with a message that names the replay mode.

#### Scenario: A score that lacks a mark
- **WHEN** the gate reads a score file that lacks its mode, model, version or time
- **THEN** the gate refuses with a message that names the absent mark.

#### Scenario: The score of another model
- **WHEN** the gate reads a `live` score at the bar, and the setting of the task `refine` names another model
- **THEN** the gate refuses with a message that names the two models.

### Requirement: The gold set records the item of each case
The gold set SHALL record the title and the body of each item that its cases name. A body SHALL hold no refine block, no job record and no gold answer of its cases.

#### Scenario: Every case names an item with a title and a body
- **WHEN** a test reads the items of the gold set and the cases that name each item
- **THEN** each of the 58 items has a title, and no case names an item that the gold set does not record

#### Scenario: No body gives an answer away
- **WHEN** a test looks in the body of each item for the gold answer of its cases and for the markers of the refine block and the job record
- **THEN** it finds none

#### Scenario: An item with an empty body
- **WHEN** a test loads a gold set whose item for an answer case holds an empty body
- **THEN** the gold set loads, and the answer case receives an item with that empty body

### Requirement: The gold-set command runs the live answerer by default
Without `--replay`, `devops roadmap eval resolve` SHALL call the live answerer of the task `refine` for each answer case and each owner case at the `base_commit` of the case, with the title and body of the item of the case. It SHALL stop before a model call that would take its spend above 1.00 USD, the cap of a gold run, and print the spend. With `--replay` it SHALL call no model.

#### Scenario: Wrong live answers lower the score
- **WHEN** a test runs the command without `--replay` with a live answerer that gives no answer for 1 or for 7 of the 58 answer cases
- **THEN** the score has 57 or 51 matched answers of 58, and only the run with 51 fails the bar

#### Scenario: Each case runs at its base commit with its item
- **WHEN** a test runs the command without `--replay`
- **THEN** the answerer receives a call for each of the 58 answer cases and the 10 owner cases with the title and body of the item of the case, and the answer step of a case reads its `base_commit`

#### Scenario: The spend cap stops the live run
- **WHEN** the spend of a run and its largest call reach the cap of a gold run
- **THEN** the command stops before the next case, prints the spend and the stop, and counts each later case as a case with no result

### Requirement: Gold score provenance
The score that `devops roadmap eval resolve` writes SHALL record the mode (`live` or `replay`), the configured model of the task `refine`, the version of the tool, the time of the run and the spend. A `replay` score SHALL record no model.

#### Scenario: A replay score is marked replay
- **WHEN** a test runs `devops roadmap eval resolve --replay` and reads the written score
- **THEN** the score has mode `replay`, no model, a version, a time and a spend of 0.0

#### Scenario: A live score is marked live
- **WHEN** a test runs `devops roadmap eval resolve` without `--replay` and reads the written score
- **THEN** the score has mode `live`, the model of the task `refine`, the version of the tool, the time of the run and the spend of the run

### Requirement: Plan-mode publish prints each question
The publish phase in mode `plan` SHALL carry the questions and the answers of each item into the published plan, so `render_resolve_plan` prints each question with its class, result, answer and sources. The title and the questions SHALL come from the private state, and an entry of the agent output that names no question of the state SHALL be dropped.

#### Scenario: Plan mode prints an answered item
- **WHEN** a test calls `publish_resolve` in mode `plan` with an item whose answer run kept an answer and renders the plan of its repository
- **THEN** the text holds the question, its class, its result, its answer and the ref of its source, and the store of the run holds no new write

#### Scenario: Plan mode prints the questions of a stopped answer run
- **WHEN** a test calls `publish_resolve` in mode `plan` with an item whose answer run stopped
- **THEN** the text names the stop of the item and holds each question with its class and source

#### Scenario: A changed agent output
- **WHEN** the agent output holds another title, an entry that names no question of the state, or an item outside the unit
- **THEN** the text holds the title of the state and none of these entries

### Requirement: A gold answer matches by what it says
An answer case SHALL match when the match judge finds that the live answer gives the same decision or fact as the gold answer. More detail in the live answer SHALL be no reason for a miss. The live answer SHALL cite a source that holds its quote at the `base_commit`, and a source of the kind `command` SHALL run at the `base_commit`. The challenger SHALL NOT decide the match.

#### Scenario: An answer gives more detail
- **WHEN** a live answer holds more detail than the gold answer, and the match judge finds the same fact
- **THEN** the case matches, and the scorer does not ask the challenger about the match

#### Scenario: An answer that says another thing
- **WHEN** the match judge finds that a live answer does not give the decision or the fact of the gold answer
- **THEN** the case misses with the result `WRONG_ANSWER`

#### Scenario: A quote that the base commit does not hold
- **WHEN** a live answer cites only quotes that their sources do not hold at the `base_commit`
- **THEN** the case misses with the result `NO_SOURCE`, and the scorer does not ask the match judge

### Requirement: The gold report shows the class and the file
The class and the file of a live answer SHALL NOT decide the match. The command SHALL print the class and the files of an answer when they are not the ones of the gold answer.

#### Scenario: Another class and another file
- **WHEN** a live answer has another class than the gold answer and cites a quote that another file holds at the `base_commit`, and the match judge finds the same fact
- **THEN** the case matches, and the output names the class and the file of the answer and of the gold answer

### Requirement: A gold replay compares the two texts
With `--replay`, `devops roadmap eval resolve` SHALL compare an answer with its gold answer after each run of spaces becomes one space, and SHALL ask no judge.

#### Scenario: Other spaces and another text
- **WHEN** `--replay` replays one reply that differs from the gold answer in its spaces only, and one reply with one more sentence
- **THEN** the first case matches, the second case misses, and no model gets a call

### Requirement: Each gold answer tells what its base commit holds
A gold answer SHALL tell what the repository holds or does at its `base_commit`. It SHALL NOT tell what the change of its item will do.

#### Scenario: The source check runs on the gold set
- **WHEN** a test runs `verify_gold_sources` on the gold set
- **THEN** it reports no failure, and the set holds 58 answer cases

### Requirement: Planted pairs test the match judge before a live run
Before the first gold case of a live run, `devops roadmap eval resolve` SHALL ask the match judge for the verdict on four planted pairs of the kinds same, more detail, opposite and other subject. When a verdict is wrong, the command SHALL stop with an error that names the kind of each wrong pair, SHALL ask no gold case, and SHALL write no score.

#### Scenario: The judge marks the opposite pair as a match
- **WHEN** a test runs the command with a judge that marks the opposite pair as a match
- **THEN** the command fails and names the pair `opposite`, no gold case gets a call, and no score file exists

#### Scenario: The judge is right on each pair
- **WHEN** a test runs the scorer with a judge that is right on the four pairs
- **THEN** the run asks the gold cases after the four pairs

### Requirement: The match judge uses the client and the cap of the gold run
The match judge SHALL run on the model of the task `refine` through the client of the answer step. Each request of the judge SHALL write a spend record and SHALL count in the spend cap of the gold run.

#### Scenario: A verdict writes a spend record
- **WHEN** a test asks the match judge for one verdict on a hosted model
- **THEN** the spend ledger holds one record of the request type `judge`, and the spend of the cap is the cost of that record

#### Scenario: The cap stops the judge
- **WHEN** the spend of the run and its largest call reach the cap before a verdict
- **THEN** the judge sends no request, and the run stops with `spend_cap`

### Requirement: The gold score holds the text and the sources of each answer
The score file SHALL hold one entry for each case that ended: the result, the gold class, the gold file, the class and the text of the answer, the reason of the match judge, and each source. A source SHALL hold its reference, its file, its quote, and a mark that tells if the source holds the quote at the `base_commit`. An answer that a check drops SHALL keep its text and its sources in the entry. The command SHALL print the path of the file.

#### Scenario: A person reads why a case fails
- **WHEN** a test runs the scorer and reads the written score
- **THEN** the entry of the case holds the text of its answer, its sources with their files, and the reason of the judge

#### Scenario: An answer that the source check drops
- **WHEN** a live answer cites a quote that its source does not hold at the `base_commit`
- **THEN** the entry holds the text of the answer and marks the source as not verified
