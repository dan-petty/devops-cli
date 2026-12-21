# roadmap-alternatives/verdicts Specification

## Purpose
The checks on a reply: which verdict the job accepts, which proposal it confirms, and which text backs an in-use flag or a rejection.

## Requirements

### Requirement: The job sets whether a tool is maintained
The job SHALL set `maintained` from the facts that a tool read, and the model SHALL NOT write it. A tool SHALL be maintained when its repository is not archived and its last push is within 12 months, or, for a package whose repository no tool read, when the deps.dev publish date of its default version is within 12 months.

#### Scenario: An archived repository
- **WHEN** the reply names a covering tool whose repository the repository read shows as archived
- **THEN** the check records the tool as not maintained

#### Scenario: A repository that is quiet for two years
- **WHEN** the reply names a covering tool whose repository read gives a last push two years ago
- **THEN** the check records the tool as not maintained

#### Scenario: A package with no repository read
- **WHEN** `deps_dev_package` returns a publish date within 12 months and no repository read gives a last push
- **THEN** the check records the tool as maintained

### Requirement: The job refuses a reply with a source no tool returned
The job SHALL refuse a reply whose `sources` or `tool_url` cite a URL that no tool returned in this run, and a `covers` or `partly` verdict with no tool, or with a tool whose facts no tool read. It SHALL skip that item and write no check for it, write the checks of the other items, record the failure of the skipped item, and then fail with an error that names each skipped item and its reason only when it wrote no check and a failure is not a refused result with no infrastructure cut.

#### Scenario: A made-up URL
- **WHEN** a reply cites `https://example.com/invented` and no tool returned that URL, and the check of another item succeeds
- **THEN** the item is skipped, no check is written for it, the other item is written, and the run does not fail

#### Scenario: Not-applicable after a tool ran
- **WHEN** a reply gives the verdict `not-applicable` and the run made a search or a fact read
- **THEN** the item is skipped with a named reason and no check is written for it

#### Scenario: A model call fails
- **WHEN** the model call of one item fails and the call of another item succeeds
- **THEN** the run writes the second item and does not fail

#### Scenario: Rejected credentials
- **WHEN** the model refuses the key on the first item
- **THEN** the run stops at that item and writes nothing

#### Scenario: Every check fails
- **WHEN** the model call of each item fails
- **THEN** the run writes no check, and then fails with an error that names each item and its reason

### Requirement: A non-skip item needs a search before any verdict
For an item that is no skip class, the check SHALL refuse a reply that follows no answered `search_web` call, and SHALL give the model one more turn to search. A second reply that follows no answered search SHALL end as a failed check: the job skips the item with a named reason and writes nothing for it. The check SHALL refuse a reply with the verdict `not-applicable` from the model, because the job sets that verdict for a skip class only.

#### Scenario: A reply with no search gets one more turn
- **WHEN** the model answers a `feat` item with the verdict `none` and no search, then searches, then answers with the verdict `none`
- **THEN** the model received three requests, the check is written with the query of the search, and the counter `devops_cli_web_searches_total` has a point

#### Scenario: Two replies with no search
- **WHEN** the model answers a `feat` item twice with a verdict and no search
- **THEN** the model received two requests, the item is skipped with the reason that the reply gives a verdict with no answered search, and nothing is written for it

#### Scenario: A not-applicable reply from the model
- **WHEN** the model searches for a `feat` item and then answers with the verdict `not-applicable`
- **THEN** the item is skipped with the reason that the job sets `not-applicable` for a skip class only, and nothing is written for it

### Requirement: A text names a tool in a form that says so
A text SHALL name a tool when it holds the full `owner/name` of the repository. It SHALL also name the tool when it holds a name of two words or more as a whole word. A name of one word SHALL name the tool only inside a code span, a link or strong emphasis. The job SHALL test the last segment of the repository or package name, and the `tool_name` of the reply. The test SHALL ignore case, and SHALL take a space, `-`, `_` and `.` as one separator.

#### Scenario: A name of two words
- **WHEN** a text says "the Argo Workflows controller" and the tool is `argoproj/argo-workflows`
- **THEN** the text names the tool

#### Scenario: A name of one word in a form that marks it
- **WHEN** a text says "Run `just` for the build." and the tool is `casey/just`
- **THEN** the text names the tool

#### Scenario: A common word in prose
- **WHEN** a text says "just add it" and the tool is `casey/just`
- **THEN** the text does not name the tool

#### Scenario: The owner and the name
- **WHEN** a text says "Run example/scanner now." and the tool is `example/scanner`
- **THEN** the text names the tool

#### Scenario: The display name of the reply
- **WHEN** a text says "DBOS Transact in-process", the tool is `dbos-inc/dbos-transact-py` and `tool_name` is "DBOS Transact"
- **THEN** the text names the tool

#### Scenario: A longer name
- **WHEN** a text says "add pytest-cov" and the tool is `pytest-dev/pytest`
- **THEN** the text does not name the tool

### Requirement: The model proposes rejected and the job confirms it

The reply MAY hold `adr` naming the ADR rejecting a `covers` or `partly` tool. Unless the tool is the item's own repository, the job SHALL give `rejected` before testing the inventory when an ADR in `decisions` has a non-chosen, non-deferred (`deferred until <condition>.`) `Considered Options` title naming the tool as its subject, ignoring link targets, prepositions, methods, and qualifiers. The block SHALL name the ADR and keep the tool URL.

#### Scenario: Temporal and a fixture ADR

- **WHEN** ADR 9001 holds the options line "Temporal and Hatchet: rejected." in strong emphasis, and the reply gives `covers` for `https://github.com/temporalio/temporal` with `adr` 9001
- **THEN** the check has the verdict `rejected`, and its block holds the tool URL and names `ADR 9001`

#### Scenario: The record

- **WHEN** a run with `--confirm` writes that check
- **THEN** the job record holds the verdict `rejected` and the tool URL
- **AND** the counter `devops_cli_roadmap_alternatives_total` has a point with the `verdict` `rejected`

#### Scenario: The display name of the tool

- **WHEN** ADR 9001 says "DBOS Transact in-process (runner-up): rejected for now.", the tool is `dbos-inc/dbos-transact-py`, and the reply gives `tool_name` "DBOS Transact" and `adr` 9001
- **THEN** the check has the verdict `rejected`

#### Scenario: A rejected tool that the item names

- **WHEN** the job confirms `adr` 9001 and the body of the item names the tool too
- **THEN** the check has the verdict `rejected`

#### Scenario: An ADR that adopts the tool

- **WHEN** an ADR names OpenSpec in its chosen option and in two options that say "rejected", and the reply gives `covers` for `https://github.com/Fission-AI/OpenSpec` with `adr` of that record
- **THEN** the check has the verdict `covers` and no ADR

#### Scenario: An unmarked rejected option

- **WHEN** ADR 0061 has an option that rejects `containers/bubblewrap` and no chosen or adopted option names it
- **THEN** the check has the verdict `rejected` and names ADR 0061

#### Scenario: The census replay

- **WHEN** the test reads ADR 0061 for bubblewrap (`True`) and deferred gVisor and agent-sandbox controller (`False`), ADR 0024 for IBM Carbon and GitHub Primer, ADR 0052 for APScheduler 4, and ADR 0049 for Argo Events
- **THEN** ADR 0061 rejects bubblewrap and does not reject deferred gVisor or agent-sandbox controller, and ADRs 0024, 0052, and 0049 reject their tools
- **AND** ADR 0005 gives `False` for `github/codeql`

#### Scenario: A deferred option

- **WHEN** ADR 0061 names `kubernetes-sigs/agent-sandbox` only in a `deferred until <condition>.` option
- **THEN** ADR 0061 returns `False` for `kubernetes-sigs/agent-sandbox`

#### Scenario: ADR 0041 defers Mastercard/restapi

- **WHEN** `rejects()` inspects ADR 0041 for `Mastercard/restapi` and `restapi`, whose `Considered Options` item states `deferred until`
- **THEN** `rejects()` returns `False`

#### Scenario: Rejected option still counts beside deferred option

- **WHEN** an ADR holds a `deferred until` option for `Tool A` and a `rejected` option for `Tool B`
- **THEN** `rejects()` returns `False` for `Tool A` and `True` for `Tool B`

### Requirement: The job drops a rejection that it cannot confirm
If the job cannot confirm the ADR of a reply, it SHALL drop the number, keep the verdict of the reply and write the check. It SHALL NOT refuse the reply for that reason. A reply with a verdict that names no tool SHALL keep its verdict.

#### Scenario: An ADR that the repository does not hold
- **WHEN** the reply gives `covers` with `adr` 99 and the repository holds no ADR 0099
- **THEN** the check has the verdict `covers` and no ADR, and refine asks its question

#### Scenario: An ADR that does not name the tool
- **WHEN** the reply gives `adr` 7 for a tool that the title and the options of ADR 0007 do not name
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR that a later ADR supersedes
- **WHEN** the reply gives `adr` 4, and ADR 0005 supersedes ADR 0004
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR that the cut left out
- **WHEN** the cut of `decisions` left out ADR 9001 and the reply gives `adr` 9001
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR with a verdict of no tool
- **WHEN** the reply gives the verdict `none` and `adr` 9001
- **THEN** the check has the verdict `none`

### Requirement: The model proposes in-use and the job confirms it
The reply MAY hold `in_use`, and `src/devops_cli/ai/tasks/roadmap_alternatives.md` SHALL state that `in_use` covers tools named as the proposed solution. The job SHALL set `in-use` via `item_names_tool` when the verdict is `covers` or `partly`, no ADR rejected the tool, and either the text names the tool URL/`reply.tool_name` or `in_use` is true with inventory matching. The job SHALL ignore its block and refine section, and name the tool in the check.

#### Scenario: The body names the tool
- **WHEN** the reply gives `covers` for `https://github.com/example/scanner` with `in_use` true, and the body says "Run example/scanner on each file."
- **THEN** the check has the verdict `in-use` and records the tool URL

#### Scenario: A partly verdict
- **WHEN** the reply gives `partly` for a tool that the item names, with `in_use` true
- **THEN** the check has the verdict `in-use`

#### Scenario: Only the block of the check names the tool
- **WHEN** the title and the body outside the block name no tool, and the block of an earlier check names `example/scanner`
- **THEN** the check keeps the verdict `covers`

#### Scenario: Only the refine section names the tool
- **WHEN** the body outside the refine section names no tool, and the refine section holds an open question that names the tool
- **THEN** the check keeps the verdict `covers`

#### Scenario: A common word for a name
- **WHEN** the body says "Just add the file." and the tool is `casey/just`
- **THEN** the check keeps the verdict `covers`
- **AND** a body that says "Run `just` for the build." gives the verdict `in-use`

### Requirement: The job drops an in-use flag that the text does not back
The job SHALL give `in-use` via `item_names_tool` when `title` or `_person_text(body)` names the tool URL repository/package name or `reply.tool_name`, even when `in_use` is false. If `in_use` is true and the title and the body name no tool of the reply, the job SHALL drop the flag, keep the verdict of the reply, and write the check, unless the inventory holds the tool.

#### Scenario: The model gives no flag
- **WHEN** the body names the tool, the reply holds `in_use` false, and the inventory does not hold the tool
- **THEN** the check gets the verdict `in-use` via `item_names_tool`, while unnamed tools keep `covers`

#### Scenario: The text does not name the tool
- **WHEN** the reply holds `in_use` true, the title and the body name no tool of the reply, and the inventory does not hold the tool
- **THEN** the check keeps the verdict `covers`, and refine asks its question

### Requirement: The model cannot give a verdict that the job sets
The job SHALL give a reply with the verdict `rejected`, `in-use` or `not-applicable` one more turn. The message SHALL say that the job sets the verdict, and name the keys `adr` and `in_use`. The job SHALL refuse a second reply with one of these verdicts. A refused reply SHALL skip its item with a named reason and write no check for it.

#### Scenario: A natural reply with in-use
- **WHEN** the model first gives the verdict `in-use`, and then gives `covers` with `in_use` true
- **THEN** the check is written with the verdict `in-use`, and the item is not skipped

#### Scenario: A second reply with a verdict of the job
- **WHEN** the model gives the verdict `rejected` twice
- **THEN** the item is skipped with the reason that the job sets that verdict, and no check is written for it

### Requirement: A chosen option wins over a not-chosen phrase

A chosen or adopted option that names the tool SHALL win over a `not chosen` or `not adopted`
phrase in the same option, so the ADR rejects no tool that it adopted.

#### Scenario: An option holds both markers

- **WHEN** an option names a tool and holds both `chosen` and `not chosen`
- **THEN** the job confirms no rejection of that tool

### Requirement: A link in a fetched page is not a source
The alternatives job SHALL accept the source URL of a page that `fetch_page` read as a source of the reply. It SHALL refuse a reply for reason `url` when the reply cites a link from the text of that page and no tool returned that link. It SHALL also refuse a reply that cites a URL that the item names when no search returned it and no tool read it. It SHALL log each refused URL.

#### Scenario: A reply cites a link of a fetched README
- **WHEN** the run searches, fetches the repository page that the search returned, and the reply cites a link from the text of that page that no search returned
- **THEN** the plan holds no check, its failure has the reason code `url`, and the WARNING line names the link

#### Scenario: A reply cites the page that the run fetched
- **WHEN** the run fetches a page that the item names, and the reply cites that page with a trailing slash
- **THEN** the plan holds one check and no failure with the reason code `url`

#### Scenario: A reply cites a URL of the item that no tool read
- **WHEN** the item body names a page, no search returned it, the run does not fetch it, and the reply cites it
- **THEN** the plan holds no check, and its failure has the reason code `url`

### Requirement: Modifiers, prepositional objects, and methods do not reject
`rejects()` SHALL NOT match a bare tool name that only modifies a different head noun, follows a preposition such as `through`, or names the object of a packaging method such as `bundling`.

#### Scenario: A Kubernetes Lease qualifier
- **WHEN** `rejects()` inspects ADR 0021 with `kubernetes/kubernetes` and `kubernetes`
- **THEN** `rejects()` returns `False`

#### Scenario: An instrument after through and a CLI qualifier
- **WHEN** `rejects()` inspects ADR 0006 with `cli/cli` and `gh`
- **THEN** `rejects()` returns `False`

#### Scenario: Bundling CodeQL CLI is a method
- **WHEN** `rejects()` inspects ADR 0005 with `github/codeql` and `CodeQL`
- **THEN** `rejects()` returns `False`

### Requirement: Job record key, block line, and plan-mode default for ADR conflicts
`decode_job_record` SHALL retain `alternatives.adr_conflict`, confirmed conflicts SHALL write `alternatives.adr_conflict`, emit a check block line naming the ADR and option, and respect `roadmap.alternatives.adr_conflicts` (`off`, `plan`, `on`; default `plan`) so `plan` changes no next step, label, or status.

#### Scenario: Decode, block line, and plan-mode behavior
- **WHEN** `decode_job_record` decodes a record holding `alternatives.adr_conflict` and `alternatives` runs in default mode `plan` on an item with a confirmed conflict
- **THEN** the decoded record retains `alternatives.adr_conflict` with the ADR number, the block displays the ADR and option, and the item keeps its existing next step, labels, and status
