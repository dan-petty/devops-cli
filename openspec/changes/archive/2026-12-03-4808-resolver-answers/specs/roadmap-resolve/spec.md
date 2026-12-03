## MODIFIED Requirements

### Requirement: Resolve command options and modes
The CLI SHALL provide `devops roadmap resolve` supporting `--item`, `--limit`, `--plan`, `--dry-run` and `--source`; `--dry-run` SHALL send zero GitHub requests and write zero records, `--plan` SHALL answer the questions and make zero writes to issues, comments, labels, or job records, and `--source` SHALL name the checkout whose HEAD the answer step reads.

#### Scenario: Help, dry-run, and plan modes
- **WHEN** `devops roadmap resolve --help`, `devops roadmap resolve --dry-run --limit 1`, and `devops roadmap resolve --plan --item <n> --source <checkout>` run against fakes
- **THEN** `--help` lists all five options and exits 0, `--dry-run` sends 0 requests, and `--plan` records 0 writes while printing the item and question class.

### Requirement: Resolve marker, record keys, service row, and resumability
`ResolveRecordKey` SHALL expose the eight `resolve.*` keys in `JobRecord`, `CONST_ROADMAP_RESOLVE_COMMENT_MARKER` SHALL belong to `CONST_ROADMAP_JOB_COMMENT_MARKERS` and `COMMENT_JOBS`, `ServiceRow.RESOLVE` SHALL equal `"resolve"`, and live runs interrupted after any single write SHALL resume without duplicate writes.

#### Scenario: Stop after each write
- **WHEN** a fake store interrupts after each write and `resolve` runs again
- **THEN** no duplicate comment or corrupt record is produced on resumption.

## ADDED Requirements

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
The post-check MUST refuse a text that gives an agent a step that AGENTS.md keeps for a person: a merge, a secret value that an agent would see, hardware, a release, an edit of `config.yaml` or a lower threshold. A sentence that names a person as the actor SHALL pass, and a repository setting or a homelab node SHALL pass.

#### Scenario: A text that tells an agent to merge
- **WHEN** a unit test gives the post-check the text `Merge the pull request after the checks pass.`
- **THEN** the post-check refuses it with the class `merges`, and the step keeps no answer.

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
A run without `--plan` MUST start only when the stored gold-set score has at least 52 of 58 answers that match in class and source, 19 of 19 `P_STEP` criteria and 0 of 10 `OWNER` answers. With no stored score, 0 answers match, and the run MUST stop with an error that names the count before it opens the store.

#### Scenario: Fifty-one matches
- **WHEN** the gate reads a score of 51 of 58
- **THEN** the gate refuses, and its message names "51 of 58".

#### Scenario: Fifty-two matches
- **WHEN** the gate reads a score of 52 of 58, 19 of 19 and 0 of 10
- **THEN** the gate passes.

#### Scenario: No stored score
- **WHEN** `devops roadmap resolve --item 1` runs with no score file
- **THEN** the command exits 1, names "0 of 58", and opens no store.

### Requirement: Answer metrics
The answer step MUST add one count of `devops_cli_roadmap_resolve_answers_total` with the class and the result of each question of an item whose comment it posts.

#### Scenario: One kept answer
- **WHEN** a unit test keeps one answer of class `K_DOC` with a verified source
- **THEN** `devops_cli_roadmap_resolve_answers_total{class="K_DOC",result="answered"}` goes up by one.

### Requirement: Useful share of answers
The useful share SHALL be the count of answered items whose status changed or that closed within 7 days of the answer, divided by the count of answered items. A run without `--plan` SHALL mark each answered item once after its 7 days and add one count of `devops_cli_roadmap_resolve_useful_total`.

#### Scenario: Two answered items, one changed
- **WHEN** a unit test gives the useful-share function two answered items, and one item changed state within 7 days
- **THEN** the function returns 0.5.

#### Scenario: A status change within 7 days
- **WHEN** an item got its answers 10 days ago and its status changed 8 days ago
- **THEN** the run marks `resolve.useful` as `true` and reports a useful share of 1.0.
