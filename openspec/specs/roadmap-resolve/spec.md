# roadmap-resolve Specification

## Purpose

Select open roadmap items with unresolved questions across `service.repos`, extract questions deterministically, classify them into `FORM`, `WAIT`, `P_STEP`, `OWNER`, or `ANSWERABLE`, index ADR 0038 and dated owner-decision comments, and persist resumable resolve state via `devops roadmap resolve`.

## Requirements

### Requirement: Resolve command options and modes
The CLI SHALL provide `devops roadmap resolve` supporting `--item`, `--limit`, `--plan`, and `--dry-run`; `--dry-run` SHALL send zero GitHub requests and write zero records, and `--plan` SHALL make zero writes to issues, comments, labels, or job records.

#### Scenario: Help, dry-run, and plan modes
- **WHEN** `devops roadmap resolve --help`, `devops roadmap resolve --dry-run --limit 1`, and `devops roadmap resolve --plan --item <n>` run against fakes
- **THEN** `--help` lists all four options and exits 0, `--dry-run` sends 0 requests, and `--plan` records 0 writes while printing the item and question class.

### Requirement: Candidate selection filters, causes, and ordering
`resolve` SHALL select open items across `service.repos` carrying any question cause (`premise` doubt, poor standards fit, `refine.next_step` person, refused judge, `Pending a person` criterion, `stage.pending` mark, or unanswered trusted comment), skipping Blocked, started, `owner/*`, untrusted, tracker, consolidated group member, 24h person-edited, 24h resolve-answered, 15m refine-read, and unchanged-input-hash items, ordered by priority, blocked-item count descending, and wait age descending.

#### Scenario: Filters, causes, and order
- **WHEN** selection runs on open items mixing excluded states, all seven causes, and varying priority, blocked counts, and wait ages
- **THEN** excluded items are skipped, all seven causes are included, and selected items sort by `(priority, -blocked_count, -wait_age)`.

### Requirement: Deterministic extraction and rule chain
The resolver SHALL extract questions from refine `Key questions`, `Pending a person` lines, `refine.judge_findings`, `stage.pending` without a PR, and unanswered trusted comments while skipping untrusted comments, and SHALL classify each question in order as `FORM`, `WAIT` (recording `wake_at`), `P_STEP`, `OWNER`, or `ANSWERABLE`.

#### Scenario: Mixed extraction and classification
- **WHEN** extraction runs over all five sources plus an untrusted comment and runs `classify_question` on mixed questions including web hosts (`#3907`) and Velero (`#2144`)
- **THEN** untrusted comments are ignored, `stage.pending` produces a question, classes follow `FORM -> WAIT -> P_STEP -> OWNER -> ANSWERABLE`, `WAIT` records `wake_at`, and `#3907` / `#2144` classify as `ANSWERABLE`.

### Requirement: Owner-only classes and owner-decision index
`OWNER_ONLY_CLASSES` SHALL define the eight owner-only classes (`merges`, `secret values`, `hardware`, `config edits`, `releases`, `spend caps`, `thresholds`, `private data`) with non-empty quotes from `AGENTS.md:11`, `AGENTS.md:16`, `AGENTS.md:21`, `CONTRIBUTING.md`, ADR 0013, or ADR 0048, and the owner-decision index SHALL read ADR 0038 first followed by dated owner-decision comments with exact quotes and no job markers while ignoring bare `OWNER` author associations.

#### Scenario: Owner index excludes bare association
- **WHEN** the index inspects ADR 0038 plus a dated owner-decision comment and a plain `OWNER` comment without a dated line or quote
- **THEN** ADR 0038 and the dated owner-decision comment are indexed while the plain `OWNER` comment is excluded.

### Requirement: Resolve marker, record keys, service row, and resumability
`ResolveRecordKey` SHALL expose the five `resolve.*` keys in `JobRecord`, `CONST_ROADMAP_RESOLVE_COMMENT_MARKER` SHALL belong to `CONST_ROADMAP_JOB_COMMENT_MARKERS` and `COMMENT_JOBS`, `ServiceRow.RESOLVE` SHALL equal `"resolve"`, and live runs interrupted after any single write SHALL resume without duplicate writes.

#### Scenario: Stop after each write
- **WHEN** a fake store interrupts after each write and `resolve` runs again
- **THEN** no duplicate comment or corrupt record is produced on resumption.

### Requirement: Owner-only quotes come from sources in force
Each quote of `OWNER_ONLY_CLASSES` SHALL be in the text of its source, on the line that the source path names when it names one, and no later record SHALL supersede that source.

#### Scenario: The spend caps class cites the record in force
- **WHEN** ADR 0047, ADR 0048 and ADR 0049 supersede ADR 0021
- **THEN** the class `spend caps` quotes ADR 0048, and its quote is in the text of ADR 0048

### Requirement: An agent step is no owner question
`classify_question` SHALL NOT give the class `OWNER` to a question about a step that `SECURITY.md` (Agent Steps) gives to an agent: the rotation of a credential whose value no agent sees, a repository setting that `devops tf converge` applies, or a homelab node that `devops infra` changes. It SHALL give the class `OWNER` to a question about a secret value that an agent would see, an exposed credential, hardware or an edit of `config.yaml`.

#### Scenario: A rotation, a ruleset and a node
- **WHEN** `classify_question` reads a question about `devops config set --generate --rotate`, a ruleset that `devops tf converge` applies, or a host that `devops infra node` restarts
- **THEN** the class is not `OWNER`

#### Scenario: A secret value and an edit of config.yaml
- **WHEN** `classify_question` reads a question about the secret value of a key, an exposed token, a GPU node to buy or a setting to add to `config.yaml`
- **THEN** the class is `OWNER`, with the owner class `secret values`, `hardware` or `config edits`
