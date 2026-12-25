# roadmap-item-labels Specification

## Purpose
How the roadmap jobs read and write an Item's Status, Priority, Value and Effort as issue labels and its job record as a hidden block of the issue body, with no request to a project board, and how a job sees a change that a person made.

## Requirements

### Requirement: One label family holds each field of an Item
The roadmap store SHALL read an Item's Status, Priority, Value and Effort each from one label family: the label is the field's name and the value in lower case, with a hyphen for each space, such as `status/in-progress` for the Status `In Progress`. A field SHALL have no value when the issue holds no label of its family.

#### Scenario: An issue with a label of each family
- **WHEN** an issue holds `priority/p1-high`, `status/in-progress`, `value/high` and `effort/low`
- **THEN** its Item has Priority `P1-High`, Status `In Progress`, Value `High` and Effort `Low`

#### Scenario: A label that a person sets
- **WHEN** a person adds `status/blocked` to an Item whose Status a job set to `New`, and leaves `status/new` on it
- **THEN** the next read gives the Item the Status `Blocked`

### Requirement: An Item is an issue with a priority label
The roadmap store SHALL list as Items the issues of the repository, open and closed and never pull requests, that hold a `priority/*` label of the family. It SHALL list as Candidates the open issues that hold none. Neither list, nor the issues that intake reads, SHALL hold an issue whose author login is in `roadmap.skip_authors`, whose default is the bot of the Renovate App. Neither list SHALL hold an issue whose body starts with `<!-- devops roadmap onboard -->`.

#### Scenario: Items and Candidates
- **WHEN** the repository holds an open issue with `priority/p2-medium`, a closed issue with `priority/p3-low`, an open issue with no `priority/*` label and a pull request with `priority/p1-high`
- **THEN** the Items are the two issues with a priority label, and the one Candidate is the open issue without one

#### Scenario: The Dependency Dashboard of Renovate
- **WHEN** `dan-petty-renovate[bot]` opened an open issue with `priority/p2-medium` and an open issue with no `priority/*` label, and a person opened the same two issues
- **THEN** the Items and the Candidates hold only the issues of the person, and the rows intake, retitle, refine, alternatives, stage, implement, open and metrics name no issue of the bot

#### Scenario: The setting names the bots
- **WHEN** `roadmap.skip_authors` holds only `another-tool[bot]`
- **THEN** an issue of `another-tool[bot]` is no Item, and an issue of `dan-petty-renovate[bot]` or of `another-tool[bot]x` is one; with an empty list, no issue is left out for its author

#### Scenario: The onboarding issue of the Service
- **WHEN** the repository holds an open issue with `priority/p2-medium` and `status/new` whose body starts with `<!-- devops roadmap onboard -->`, and an open issue whose body starts with the same marker and holds no `priority/*` label
- **THEN** the Items and the Candidates hold neither issue

### Requirement: A job sets a field by replacing the family's labels
A job's write of a field SHALL remove every label of the field's family from the issue, SHALL add the label of the value, and SHALL write the issue's labels and its job record in one request. A value that is not one of the field's values SHALL raise before any write.

#### Scenario: A job sets the Status
- **WHEN** a job sets the Status of an Item that holds `status/new` and `type/bug` to `Ready`
- **THEN** the issue holds `status/ready` and `type/bug`, its job record names `Ready` for Status, and one write request was sent

#### Scenario: A value that is not a Status
- **WHEN** a job sets the Status of an Item to `Done`
- **THEN** the write raises and the issue is unchanged

### Requirement: A job never reverts a person's change
Before a job writes a field, the store SHALL read the issue. When the field's value there differs from the value that the store read, and from the value that the job writes, the write SHALL raise `RoadmapItemChangedError` and SHALL change nothing.

#### Scenario: A person changed the Status after the read
- **WHEN** a job read an Item with Status `New`, a person then set `status/blocked`, and the job sets the Status to `Ready`
- **THEN** the write raises `RoadmapItemChangedError`, and the issue holds `status/blocked`

### Requirement: The issue body holds the job record
The store SHALL keep an Item's job record in a block `<!-- devops-roadmap-record {...} -->` at the end of the issue body. The body that the store returns SHALL hold no such block, and a body write SHALL keep the issue's block. A block that is not a JSON object SHALL read as an empty record.

#### Scenario: A body write keeps the record
- **WHEN** refine writes a new body to an Item whose job record holds a mark
- **THEN** the body that the store returns is the new body, and the job record still holds the mark

#### Scenario: A person breaks the block
- **WHEN** the record block of an issue holds text that is not JSON
- **THEN** the store reads the issue with an empty job record

### Requirement: Only the comment at the end of the body is the record block
The store SHALL read as the job record block only a comment that is the last block of the issue body. A person can open a fence or an HTML block above the record block and not close it. Only a blank line closes an HTML block such as `<details>`. Then the store SHALL read the record with a JSON object on the last line. Each other quote of the block in a code span or a code block SHALL stay in the body. So SHALL a comment that more text follows. Neither SHALL read as a record or log a warning.

#### Scenario: A body quotes the record format
- **WHEN** the body of an issue quotes the record block in a code span, a fenced code block or an indented code block, or holds the comment before more text
- **THEN** the store returns the body with the quote, reads an empty job record, logs no warning, and the next write of the record keeps the quote

#### Scenario: A person opens a block above the record
- **WHEN** a person opens a backtick fence, a tilde fence, a `<pre>` block or a comment above the record block that a job wrote, and does not close it
- **THEN** the store reads the record, and the body that it gives is the body of the person without the record block

#### Scenario: The next write closes the block of the person
- **WHEN** a job writes a mark to an issue in which a person opened a block above the record block
- **THEN** CommonMark parses the record block of the written body as its last HTML block, the record holds the keys of the old record and the mark, the body holds one record block, and the text of the person keeps its rendered form

#### Scenario: A fence above a job block and the record
- **WHEN** a person opens a fence above the refine block and the record block, and a job then writes a mark
- **THEN** the body holds one record block with the keys of the old record and the mark, and a read finds the same section

#### Scenario: A quote in an open block that holds no JSON object
- **WHEN** the last line of a body is a quote of the record block that holds no JSON object, in a fence that the body leaves open
- **THEN** the store returns the body with the quote, reads an empty job record and logs no warning

#### Scenario: A quote in an open block that holds a JSON object
- **WHEN** the last line of a body is a quote of the record block that holds a JSON object, in a fence that the body leaves open
- **THEN** the store reads the JSON object of the quote as the job record, and the next write closes the fence before the record block

#### Scenario: The GitHub store keeps the record below an open block
- **WHEN** the GitHub store writes two marks from one read of an issue in which a person opened a fence above the record block
- **THEN** it sends one `PATCH` for each mark, the record holds the keys of the old record and both marks, and `devops_cli_roadmap_record_lost_edit_total` does not change

#### Scenario: A person puts an HTML block directly above the record
- **WHEN** a person puts `<details>`, `<div>` or `<div>x</div>` on the line directly above the record block that a job wrote
- **THEN** the store reads the record, and the body that it gives is the body of the person without the record line
- **AND** the next write of a mark puts a blank line before the record block
- **AND** the body holds one record block with the keys of the old record and the mark

### Requirement: No roadmap job reads or writes a project board
Intake, refine, return, run and the project metrics SHALL send no request to GitHub Projects, and SHALL read no `.github/roadmap.toml`.

#### Scenario: Intake places a candidate
- **WHEN** intake places a candidate against the GitHub fake at the process edge
- **THEN** no request that the fake records names a project, `projectV2` or `.github/roadmap.toml`

### Requirement: The Status follows the pull request that delivers the item

`devops pr create` SHALL set the Status of the open item that the new pull request closes to In
Progress, and `devops pr ready` SHALL set it to In Review. A pull request that closes no open
item of its repository SHALL change nothing.

#### Scenario: A draft that closes a Ready item

- **WHEN** a person runs `devops pr create` for a pull request that closes the Ready item 7
- **THEN** item 7 has the Status In Progress

#### Scenario: A ready pull request of an In Progress item

- **WHEN** a person runs `devops pr ready` for a pull request that closes the In Progress item 7
- **THEN** item 7 has the Status In Review

#### Scenario: A pull request that closes no item

- **WHEN** `devops pr create` runs for a pull request that closes no issue
- **THEN** no label changes

### Requirement: A new pull request waits for its closing issue

GitHub links the closing issue after the pull request opens, so `devops pr create` SHALL read the
closing issues again for a bounded time until one is linked. When the bounded time ends with no
linked issue, the command SHALL warn and SHALL exit 0. The function that writes the Status SHALL
return the number of the open issue the pull request closes, and None when it closes none.

#### Scenario: The link appears after the first read

- **WHEN** the first read of the closing issues returns no issue and the second returns item 7
- **THEN** `devops pr create` sets item 7 to In Progress

#### Scenario: No closing issue appears

- **WHEN** every read of the closing issues returns no issue before the bounded time ends
- **THEN** the command warns that it found no closing issue and exits 0

#### Scenario: The writer returns the issue it moves

- **WHEN** the Status writer moves item 7 to In Progress
- **THEN** it returns 7

#### Scenario: The writer returns a linked issue whose Status stays

- **WHEN** the Status writer finds linked item 7, whose Status stays Blocked
- **THEN** it returns 7

### Requirement: A Status moves forward only
In Progress SHALL replace no Status but New, Ready, Planned or none. In Review SHALL replace those and In Progress. Both SHALL also replace a Blocked Status that a job recorded with a stop on record (`implement.stopped`). A Blocked Status that a person set by hand SHALL stay.

#### Scenario: An item that is Blocked or already In Review
- **WHEN** `devops pr create` runs for a pull request that closes an item that a person set Blocked, or an item that is In Review
- **THEN** the Status of the item does not change

#### Scenario: An item that is Planned
- **WHEN** `devops pr create` runs for a pull request that closes a Planned item
- **THEN** the Status of the item is In Progress

#### Scenario: An item that a stop of a job set Blocked, then pr create
- **WHEN** `devops pr create` runs for a pull request that closes an item that is Blocked, whose recorded Status is Blocked and whose record holds `implement.stopped`
- **THEN** the Status of the item is In Progress

#### Scenario: An item that a stop of a job set Blocked, then pr ready
- **WHEN** `devops pr ready` runs for a pull request that closes an item that is Blocked, whose recorded Status is Blocked and whose record holds `implement.stopped`
- **THEN** the Status of the item is In Review

### Requirement: A failed Status write is reported
When the closing issues cannot be read or the Status cannot be written, the command SHALL exit 1 and name the pull request and the reason.

#### Scenario: The closing issues cannot be read
- **WHEN** the read of the closing issues fails with "HTTP 502"
- **THEN** the command exits 1 and its message names the reason

### Requirement: A closed issue holds no Status and no Owner label
Each round of the row `implement` of the Service SHALL remove every `status/*` label and every `owner/*` label of each closed issue of its repository, with one label removal request for each label, and SHALL remove no other label. The trigger of an `issues.closed` delivery SHALL make the row due. The row SHALL read the issue again before it removes a label, and SHALL keep the labels of an issue that is open at that read. No file in the repository SHALL be needed for the removal.

#### Scenario: An issues.closed delivery
- **WHEN** the row `implement` succeeded 1 minute ago, and a round runs for the trigger `("webhook", "issues", "closed")` of a closed issue that holds `status/ready`
- **THEN** the row runs, and it sends exactly one label removal request, for `status/ready`

#### Scenario: A merge closes an issue
- **WHEN** a round runs with a closed issue that holds `status/in-review`, `owner/agent` and `type/bug`
- **THEN** the round sends one label removal request for `status/in-review` and one for `owner/agent`, and the issue keeps `type/bug`

#### Scenario: A closed issue with two status labels
- **WHEN** a round runs with a closed issue that holds `status/ready`, `status/in-review` and `priority/p2-medium`
- **THEN** the round sends exactly two label removal requests, for `status/ready` and `status/in-review`

#### Scenario: A closed issue with no managed label
- **WHEN** a round runs with a closed issue that holds only `priority/p2-medium`
- **THEN** the round sends no label removal request

#### Scenario: A label that no delivery removed
- **WHEN** a round runs with no trigger, and a closed issue holds `owner/agent`
- **THEN** the issue loses `owner/agent`, and the next round sends no label removal request

#### Scenario: A person reopens the issue after the listing
- **WHEN** the listing of the round shows a closed issue with `status/ready`, and a person reopens the issue before the removal
- **THEN** the issue keeps `status/ready`

### Requirement: Two writers of one issue keep each other's keys of the job record
Each write of the job record of an issue (a field write with its marks, a mark write and a body write) SHALL read the issue, and SHALL send its `PATCH`, before another write of the process reads that issue. A write SHALL change only the keys it names and keep every other key of the record that the issue holds at its read. This holds for stores that different lanes of the Service opened.

#### Scenario: A field write with refine marks and a mark write of the implement row
- **WHEN** one store sets the Status of an Item with the mark `refine.body_hash`, and while it holds its read, a second store sets `implement.job` on the same Item
- **THEN** the record of the Item holds both keys, and the Status

#### Scenario: A body write and a mark write
- **WHEN** one store writes a new body to an issue, and while it holds its read, a second store sets `implement.job`
- **THEN** the issue holds the new body, and its record holds `implement.job`

### Requirement: One label family holds the owner of an Item
The roadmap store SHALL read an Item's Owner from the family `owner/service`, `owner/agent` and `owner/human`, and SHALL write it with the rules of the other fields: a job replaces the family, the record names the value the job set, and a write raises `RoadmapItemChangedError` when someone changed the owner since the store read it. An Item with no label of the family SHALL have no owner. The package SHALL declare the label of every value of every field.

#### Scenario: An issue with an owner label
- **WHEN** an issue holds `priority/p2-medium` and `owner/agent`
- **THEN** its Item has the Owner `Agent`

#### Scenario: A person adds a label to a claim of the Service
- **WHEN** a job set the Owner `Service`, and a person adds `owner/human` and leaves `owner/service`
- **THEN** the next read gives the Item the Owner `Human`

#### Scenario: A person changed the owner after the read
- **WHEN** a job read an Item with no owner, a person then set `owner/human`, and the job sets the Owner `Service`
- **THEN** the write raises `RoadmapItemChangedError` and the issue holds `owner/human`

#### Scenario: The labels file declares the labels
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `.github/labels.yml` and `uv run devops gh label sync --dry-run` plans labels from `declared_label_specs`
- **THEN** the planned labels include `owner/service`, `owner/agent`, `owner/human` and every Status, Priority, Value, and Effort label

### Requirement: The Status family has six labels
The Status family SHALL hold `status/new`, `status/ready`, `status/planned`, `status/in-progress`, `status/in-review` and `status/blocked`, in this order. The package SHALL declare each of them.

#### Scenario: The labels file
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `.github/labels.yml` and `uv run devops gh label sync --dry-run` plans labels from `declared_label_specs`
- **THEN** the planned labels hold all six `status/*` labels from the package

#### Scenario: A Planned issue
- **WHEN** an issue holds `status/planned`
- **THEN** its Item has the Status `Planned`

### Requirement: The Service sets the Status from the job record
One function SHALL derive the Status of an item, in this order: New while it waits for refine, In Review while its pull request is ready, In Progress while a Job or a pull request works on it, Blocked while the record holds `implement.stopped`, Planned when its plan is on the default branch, else Ready. The sweep of the rows `implement`, `stage` and `watch` SHALL write it for no item that is New, Blocked or closed. Only a clear rule of the row `implement` SHALL end Blocked.

#### Scenario: A round from staging to a closed issue
- **WHEN** an item is staged, its plan is merged, a Job is made for it, the Job marks its pull request ready, and the issue closes
- **THEN** its label is `status/ready`, then `status/planned`, then `status/in-progress`, then `status/in-review` (set by the Job), and then none

#### Scenario: A drift
- **WHEN** an item holds `status/ready` that a job wrote and its plan is on the default branch
- **THEN** the next round of the row `implement` or `stage` replaces the label with `status/planned`

#### Scenario: A plan pull request that merged
- **WHEN** the row `watch` reads the recorded stage pull request of a Ready item and it is merged
- **THEN** the item is Planned

#### Scenario: A stop on a Ready item
- **WHEN** an item holds `status/ready` that a job wrote and its record holds `implement.stopped`
- **THEN** the next sweep replaces the label with `status/blocked`

#### Scenario: An item in another Status
- **WHEN** an item is New or Blocked, or it is In Progress or In Review and holds an owner, a Job or an open pull request that works on it
- **THEN** no sweep changes its label

#### Scenario: The order of the facts
- **WHEN** the facts say that the item waits for refine and that its pull request is ready for review, or that its pull request is ready for review and a Job holds it, or that its pull request is open and a stop is on record
- **THEN** the derived Status is New, In Review and In Progress, in that order

### Requirement: The Service never reverts a person's Status
The Service SHALL write the Status of an item only when its label equals the Status that a job last recorded for it. A label that a person set, or added next to the recorded one, SHALL stay. The sweep SHALL read the issue again before it writes, and SHALL skip an item that a person or another lane changed, or that closed, since the cached read. A write after a change in the last milliseconds SHALL raise `RoadmapItemChangedError` and change nothing.

#### Scenario: A person moves the label
- **WHEN** a job recorded Planned for an item and a person then sets `status/ready`, and the plan is on the default branch
- **THEN** the round leaves `status/ready`

#### Scenario: A change after the cached read
- **WHEN** a person sets a label, or the issue closes, after the sweep read the issue list and before it writes
- **THEN** the sweep writes nothing for that item and reports no failure

#### Scenario: An item with no record
- **WHEN** a person labeled an item `status/ready` and no job ever wrote its Status
- **THEN** the round leaves the label

### Requirement: The package declares the workflow labels
The package SHALL declare each label that the roadmap code reads or writes, with its color and description. `.github/labels.yml` SHALL hold only the labels of its repository. A reader of the file SHALL get the workflow labels first, then each file label that no workflow label names. Each label color SHALL be a design token color.

#### Scenario: Every written label is declared
- **WHEN** a test collects the field labels, the type labels, `source/agent` and `verdict/fix-implementation` from the constants
- **THEN** the package list holds each of them

#### Scenario: The labels file holds no workflow label
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `.github/labels.yml` and `uv run devops gh label sync --dry-run` runs
- **THEN** `.github/labels.yml` declares only repository labels with no `type/`, `status/`, `priority/`, `value/`, `effort/`, `owner/`, `review/`, `plan/`, `verdict/`, or `source/` workflow label

#### Scenario: A file label that names a workflow label
- **WHEN** a labels file holds `scope/cli` and `status/new` with the color `FFFFFF`
- **THEN** the reader gives the workflow labels, then `scope/cli`, and `status/new` keeps the color of the package

### Requirement: Every job writes the Status through one writer
Every job and command that sets the Status of an item SHALL write it through `write_status` of `src/devops_cli/roadmap/status_sync.py`. The writer SHALL derive the Status from the facts of its caller, SHALL write the label only when it differs, and SHALL read the issue again after the write. When the label is equal, it SHALL write only the marks and the body of its caller. A dry run SHALL send no request and SHALL return the would-be write.

#### Scenario: An equal label
- **WHEN** the writer gets facts whose Status is the label of the item
- **THEN** it sends no label write and no read

#### Scenario: A changed label
- **WHEN** the facts give another Status than the label of the item
- **THEN** the writer sends one label write and one read of the issue, and the label is the derived Status

#### Scenario: A dry run
- **WHEN** the writer runs as a dry run
- **THEN** it sends no request, and it returns the label of the item and the derived Status

### Requirement: A lost Status write fails
A label that is not the written Status when the writer reads the issue after its write SHALL raise `RoadmapStatusLostError` with the error code `ROADMAP_STATUS_LOST`. The dry-run plan of a job SHALL list that read after each Status write.

#### Scenario: A lost write
- **WHEN** another writer puts the old label back between the write and the read
- **THEN** the writer raises `RoadmapStatusLostError`, and its message names the item, the written Status and the label that the read found

### Requirement: No other module writes a Status label
No module of `src/devops_cli` other than `roadmap/status_sync.py` and the stores SHALL add or remove a Status label. A structural test SHALL hold this.

#### Scenario: A direct write
- **WHEN** another module calls `set_field` with `ItemField.STATUS`, or adds or removes a `status/` label
- **THEN** the structural test fails and names the file and the line

### Requirement: The Status writer guards an equal label
When the label of the item that its caller read equals the derived Status, and someone changed the Status since that read, `write_status` SHALL raise `RoadmapItemChangedError` and SHALL write no mark and no body (ADR 0042).

#### Scenario: An equal label that someone changed since the read
- **WHEN** a caller read the item as Ready, a person then set `status/new`, and the caller writes Ready with marks and a body
- **THEN** the writer raises `RoadmapItemChangedError`, the issue holds `status/new`, and its marks and body are as they were

### Requirement: A record write closes the block that the body leaves open
A body can end inside a fenced code block, or an HTML block that only an end text ends, such as a comment or `<pre>`. Then the store SHALL put the close of that block on a line of its own before the record block. When job blocks end that block for a read, the close SHALL go before the first of them. The record block SHALL stay the last block of the body. The close SHALL add no empty line to the block. A body with no open block SHALL get no close. The close SHALL count as no edit of a person.

#### Scenario: A body ends in an open block
- **WHEN** a job writes a mark to an issue whose body ends in an open backtick fence, an open tilde fence, an open `<!--` or an open `<pre>`
- **THEN** the store reads the mark back, and the body that it gives is the body with the close of the block on a line of its own after it

#### Scenario: A job block at the end of an open block
- **WHEN** a job writes a mark to an issue whose body has the refine block at the end of an open fence or an open `<pre>` of a person
- **THEN** the store puts the close before the start marker, and a read of the written body finds the same section and the mark

#### Scenario: A body with no open block
- **WHEN** the store writes a record block after a body that leaves no block open
- **THEN** the text that it writes is the body, a blank line and the record block, as before

#### Scenario: The next rounds see no change
- **WHEN** a job writes the hash of the body after each round in which the hash differs from the recorded hash, four rounds in a row, on a body that ends in an open fence
- **THEN** only the first two rounds see a change, and the body holds one record block

#### Scenario: The GitHub store counts no lost edit for the close
- **WHEN** the GitHub store writes two marks from one read of the item to a body that ends in an open fence
- **THEN** it sends one `PATCH` for each mark, the record holds both marks, and `devops_cli_roadmap_record_lost_edit_total` does not change

### Requirement: A record is the record of the issue that it was written for
The store SHALL read the record block of an issue as an empty job record when the block was written for another issue: a branch that it names in `stage.branch`, in `implement.branch` or in the intent mark `stage.pending` names another issue number than the number of the issue. A branch that names no issue number SHALL tell nothing, and so SHALL a block that names no branch.

#### Scenario: A branch names another issue number
- **WHEN** the body of issue 7 holds a block with `stage.branch` `feat/4107-add-the-rows`, `stage.pr`, `refine.blocked_by` and a Status
- **THEN** the job record of item 7 is empty

#### Scenario: The branch names the issue
- **WHEN** the body of issue 7 holds a block with `stage.branch` `feat/7-add-the-rows`, `stage.pr` and a Status
- **THEN** the job record of item 7 holds each value

#### Scenario: The block names no branch
- **WHEN** the body of issue 7 holds a block with `stage.pr`, a Status and `refine.body_hash`, and no branch
- **THEN** the job record of item 7 holds each value

#### Scenario: A branch that names no issue number
- **WHEN** the body of issue 7 holds a block with `stage.branch` `main` and `refine.body_hash`
- **THEN** the job record of item 7 holds both values

### Requirement: Each reader gives an empty record for the block of another issue
The GitHub store, in the read of one issue and in the listing of every issue, and the reader of an issue event of the Service SHALL read a block by the rule of the record of an issue. The Item and the issue of a read SHALL say whether the body holds a block that was written for another issue (`foreign_record`).

#### Scenario: A block whose branch names another issue number
- **WHEN** the body of issue 7 holds a block with `stage.branch` `feat/4107-add-the-rows`
- **THEN** the read of the issue, the listing and the reader of an issue event each give an empty job record, and each says that the body holds the record of another issue

#### Scenario: A block whose branch names the issue
- **WHEN** the body of issue 7 holds a block with `stage.branch` `feat/7-add-the-rows`, `stage.pr` and a Status
- **THEN** each reader gives each value, and none says that the body holds the record of another issue

### Requirement: One record write replaces a record of another issue
A record write to an issue whose block was written for another issue SHALL merge into no key of that block. The block after the write SHALL hold the keys of the write, and no other key. A write with no mark SHALL leave the body with no block. A record write to the record of the issue SHALL keep each key of the block and SHALL add no key that the write does not name.

#### Scenario: A mark write
- **WHEN** the body of issue 7 holds the block of another issue with `stage.branch` `feat/4107-add-the-rows`, `stage.pr`, `implement.job`, a Status and a key of another version, and a job sets `refine.body_hash`
- **THEN** the block of the body holds `refine.body_hash`, and no other key

#### Scenario: A write with no mark
- **WHEN** the body of issue 7 holds the block of another issue, and a job sends a record write with no mark
- **THEN** the store sends one `PATCH`, and the body holds its text and no block

#### Scenario: A field write
- **WHEN** the body of issue 7 holds the block of another issue with `stage.branch` `feat/4107-add-the-rows` and a Status, and a job sets the Status to Ready
- **THEN** the block of the body holds the Status Ready, and no other key

#### Scenario: A mark write to the record of the issue
- **WHEN** the body of issue 7 holds a block with a Status, `stage.branch` `feat/7-add-the-rows`, `stage.pr` and a key of another version, and a job sets `stage.ready`
- **THEN** the block of the body holds each of these keys with its value and `stage.ready`, and no other key

### Requirement: Closed-issue clear reads the issue fresh
`clear_closed_labels` SHALL read the issue with `store.issue(number, fresh=True)` before removing its `status/*` and `owner/*` labels, removing those labels when the fresh read reports closed and keeping all labels when the fresh read reports open.

#### Scenario: Cache reports open while GitHub is closed
- **WHEN** `store.issue(number)` returns a cached open issue, `store.issue(number, fresh=True)` returns a closed issue with `status/in-review`, `owner/agent`, and `priority/p2-medium`, and `clear_closed_issues` runs
- **THEN** `clear_closed_issues` reads with `fresh=True`, removes `status/in-review` and `owner/agent`, and keeps `priority/p2-medium`

#### Scenario: Cache reports closed while GitHub is open
- **WHEN** `store.issue(number)` returns a cached closed issue, `store.issue(number, fresh=True)` returns an open issue, and `clear_closed_issues` runs
- **THEN** `clear_closed_issues` reads with `fresh=True` and sends no label removal

### Requirement: The onboarding issue of the Service is no work item
The roadmap store SHALL apply one start-of-body test to each issue that it lists: an issue whose body starts, after the leading whitespace, with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, the text `<!-- devops roadmap onboard -->`, SHALL be no Item and no Candidate, and no selection of a roadmap row SHALL hold it. An issue whose body holds the marker after other text SHALL stay an Item or a Candidate.

#### Scenario: Leading whitespace before the marker
- **WHEN** the body of an issue starts with a blank line or with spaces and then `<!-- devops roadmap onboard -->`
- **THEN** the Items and the Candidates hold no such issue

#### Scenario: A body that quotes the marker
- **WHEN** the body of an issue holds other text and then `<!-- devops roadmap onboard -->`, and the issue holds `priority/p2-medium`
- **THEN** the Items hold that issue

### Requirement: The plan draft of a staged item is no work on the item
The Status sweep SHALL NOT count the recorded plan pull request of an Item that waits for its implement Job as a pull request that works on the Item. The recorded plan draft SHALL count as work on an Item in In Review, and on an Item in In Progress whose `implement.branch` is the branch of the plan and whose `implement.result` is empty or `drafted`. Each other open pull request whose branch names the Item SHALL count as work.

#### Scenario: A staged item next to an item in review
- **WHEN** a Ready bug item has an open plan draft, a second item with no owner holds In Review with an open pull request, and an implement round runs
- **THEN** the round creates one implement Job for the first item, and the second item keeps In Review

#### Scenario: A pull request that a person opened by hand
- **WHEN** a sweep reads an item in In Review with an open pull request, and a Ready item and a Planned item that each have an open pull request other than their recorded plan
- **THEN** the sweep sets the Ready item and the Planned item to In Progress

#### Scenario: A plan draft that is recorded after the listing
- **WHEN** the stage job opens and records the plan draft after the sweep listed the item and before the sweep reads the open pull requests
- **THEN** the item keeps its Status

#### Scenario: A sweep of a stuck item in In Progress
- **WHEN** a sweep reads an open item in In Progress with no owner, no running Job, an `implement.branch` that is empty or an `implement.result` that is `stopped`, `yielded` or `skipped`, its Status equal to the Status that the job record holds, and its only open pull request is its recorded plan draft
- **THEN** the sweep writes `status/ready`, or `status/planned` when its change folder is on the default branch

#### Scenario: A staged item in In Review
- **WHEN** a sweep reads an open item in In Review with no owner, no running Job and no open pull request other than its recorded plan draft
- **THEN** the sweep writes nothing and the item keeps In Review

#### Scenario: A plan draft that is also the delivery pull request
- **WHEN** a sweep reads an open item in In Progress whose only open pull request is its recorded plan draft, `stage.branch` and `implement.branch` of its record hold one branch, and `implement.result` is empty or `drafted`
- **THEN** the sweep writes nothing and the item keeps In Progress

#### Scenario: A waiting item whose implement run ended on the plan branch
- **WHEN** a sweep reads a Ready item or a Planned item whose only open pull request is its recorded plan draft, and `implement.branch` and `implement.pr` of its record name that pull request
- **THEN** the item keeps its Status and the row `implement` can take it

### Requirement: One work rule serves the Status sweep and the claim release
The Status sweep and `devops roadmap release` SHALL call one function, `status_sync.work_is_open`, to decide whether an open pull request works on an Item. The sweep SHALL derive the facts of each Item that it owns with it, and the release SHALL use it for the open pull request fact of `released_facts`, judged by the Status that `claim.replaced_status` holds.

#### Scenario: The release and the sweep give one answer for a staged item
- **WHEN** a test calls `released_facts` for an open Item in In Progress whose record names its only open pull request as its plan draft, and then runs `sync_statuses` over that Item after the release
- **THEN** the facts of `released_facts` hold `pull_open` false, and the sweep writes the same Status that the release wrote
