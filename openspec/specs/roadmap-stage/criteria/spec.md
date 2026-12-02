# roadmap-stage/criteria Specification

## Purpose
The acceptance criteria of a plan: the map from each criterion of the issue to a task group, the refusal of an unmapped criterion, and the criteria section of tasks.md.

## Requirements

### Requirement: Criteria mapping in the stage reply
The stage reply SHALL hold a `criteria` list in which each entry gives the text of one acceptance criterion of the issue and either the number of the group that delivers it or `pending-person` with a reason. An acceptance criterion SHALL be a top-level item of a list under a heading `Acceptance criteria` in the text of the issue body that a person wrote, before the block of the refine job. An issue with no such list SHALL have no criterion.

#### Scenario: Every criterion is mapped
- **WHEN** The issue has three acceptance criteria and the reply's `criteria` list holds an entry for each, with a group number or `pending-person` and a reason
- **THEN** `check_proposal` returns no problem for the criteria mapping

#### Scenario: The list of the refine block is not read
- **WHEN** The issue body holds a list under `Acceptance criteria` in the refine block as well, and the reply maps the items of the list that a person wrote
- **THEN** `check_proposal` returns no problem for the criteria mapping

#### Scenario: The issue has no acceptance list
- **WHEN** The issue body has no heading `Acceptance criteria` and the reply's `criteria` list is empty
- **THEN** `check_proposal` returns no problem for the criteria mapping

#### Scenario: A pending-person entry has no reason
- **WHEN** An entry of `criteria` gives `pending-person` and a blank reason
- **THEN** the reply breaks the schema and goes back to the model

### Requirement: A pending-person criterion resolves through the issue's own text
`criterion_problems` SHALL resolve a `pending-person` entry whose criterion the reader cut at a comma to the longest acceptance criterion of the issue that the entry's criterion and reason start with, and the rest of the text SHALL be the reason.

#### Scenario: A pending-person criterion with a comma
- **WHEN** the entry's criterion is `Add the label` and its reason is `keep the title, because the label is missing`, and the issue criterion is `Add the label, keep the title`
- **THEN** the entry maps to `Add the label, keep the title` with no problem

#### Scenario: A pending-person reason with a comma
- **WHEN** the entry's criterion is `Add the label` and its reason is `because the label is missing, and the title is short`, and the issue criterion is `Add the label`
- **THEN** the entry keeps the whole reason and maps with no problem

#### Scenario: The longest criterion wins
- **WHEN** the issue holds `Add the label` and `Add the label, keep the title`, and the entry reads `Add the label` with the reason `keep the title, because the label is missing`
- **THEN** the entry maps to `Add the label, keep the title`

#### Scenario: No criterion matches
- **WHEN** the entry reads `Unknown text` and the issue holds no such criterion
- **THEN** `criterion_problems` reports the unmatched entry

### Requirement: An unmapped criterion is refused
`check_proposal` SHALL refuse a reply that leaves an acceptance criterion of the issue with no entry in `criteria`, an entry that names a group the plan does not have, and an entry whose text is not an acceptance criterion that a person wrote in the issue body. The problem SHALL quote the exact text of the entry. The check SHALL read the body of the issue with the block of the refine job cut off. The stage prompt SHALL state that the check refuses an entry that no person wrote.

#### Scenario: One of three criteria is unmapped
- **WHEN** The issue has three acceptance criteria and the reply's `criteria` list maps only two
- **THEN** `check_proposal` returns a problem that quotes the text of the unmapped criterion

#### Scenario: The retry copies the text
- **WHEN** The first reply leaves a criterion out and the second reply maps it
- **THEN** the second request to the model holds the problem with the exact text, and the item is staged

#### Scenario: An entry names a group that does not exist
- **WHEN** An entry of `criteria` names group 3 and the plan has 2 groups
- **THEN** `check_proposal` returns a problem that names the criterion and the count of groups

#### Scenario: An entry copies a criterion of the refine block
- **WHEN** The issue body has no `Acceptance criteria` heading outside the refine block and the reply holds one criterion of the refine block
- **THEN** `check_proposal` returns one problem that quotes the copied criterion and says that no person wrote it

#### Scenario: An issue with no person-written list takes an empty list
- **WHEN** The issue body has no `Acceptance criteria` heading outside the refine block and the reply's `criteria` list is empty
- **THEN** `check_proposal` returns no problem for the criteria mapping

### Requirement: Criteria section in tasks.md
The `tasks.md` of a staged plan SHALL hold a `## Criteria` section before `## Workflow follow-up`. It SHALL list each criterion as a bullet with no checkbox, and each bullet SHALL start with a fixed word: `Group <n>:` and the criterion, or `Pending person:` and one JSON object with the keys `criterion` and `reason`. A criterion that reads as a heading or a task SHALL add no group and no task.

#### Scenario: Staged plan shows the mapping
- **WHEN** A plan is rendered with criteria mapped to groups
- **THEN** `tasks.md` holds a `## Criteria` section with one line for each criterion, as `Group <n>: <criterion>` or `Pending person:` and one JSON object with the keys `criterion` and `reason`

#### Scenario: A plan with no criterion has no section
- **WHEN** A plan is rendered with an empty `criteria` list
- **THEN** `tasks.md` holds no `## Criteria` section

#### Scenario: A criterion that reads as a heading
- **WHEN** a criterion of the issue is `## 2. Cleanup`
- **THEN** the gate accepts the entry that copies it, and `tasks.md` holds the group 1 only

### Requirement: A split moves the criteria with the groups
The split request SHALL hold the `criteria` list, the split reply SHALL give it again with the numbers of the new groups, and the job SHALL check it as it checks the first reply.

#### Scenario: A split renumbers the groups
- **WHEN** The model splits a group and gives the criteria with the new group numbers
- **THEN** `tasks.md` shows the new numbers

### Requirement: The replay judges the criteria gate on plans with a criteria list
The golden-set replay SHALL run the `criteria` gate on a plan that has a `criteria` list, and SHALL not judge a recorded plan that has none. The `criteria` gate SHALL refuse a plan with an entry that no person wrote.

#### Scenario: A plan leaves a criterion out
- **WHEN** The replay runs a plan with a `criteria` list that leaves one criterion of its issue out
- **THEN** the `criteria` gate refuses the plan

#### Scenario: A recorded plan has no list
- **WHEN** The replay runs a recorded plan with no `criteria` key
- **THEN** the `criteria` gate finds no problem

#### Scenario: The criteria gate refuses an entry that no person wrote
- **WHEN** The replay runs a plan whose `criteria` entry names a criterion that no person wrote in the issue body
- **THEN** the `criteria` gate returns one problem that quotes the unknown entry

### Requirement: A struck-through acceptance criterion is not a criterion
`acceptance_criteria` SHALL omit a top-level checklist item whose text starts and ends with `~~`, whether the task marker is unchecked or checked. It SHALL keep a non-struck item, an inline `~~` span included, in its original order.

#### Scenario: An unchecked struck item
- **WHEN** the section holds `- ~~[ ] Dropped criterion~~`
- **THEN** `acceptance_criteria` returns no item

#### Scenario: A checked struck item
- **WHEN** the section holds `- ~~[x] Dropped criterion~~`
- **THEN** `acceptance_criteria` returns no item

#### Scenario: A mixed list
- **WHEN** the section holds `- ~~[ ] Dropped~~`, `- [ ] Kept one` and `- [x] Kept two`
- **THEN** `acceptance_criteria` returns `["Kept one", "Kept two"]`

#### Scenario: An inline span in an active item
- **WHEN** the section holds `- [ ] Keep ~~this~~ text`
- **THEN** `acceptance_criteria` returns `["Keep ~~this~~ text"]`

### Requirement: A criterion entry holds what its line holds
The class `StageCriterion` SHALL fold its `criterion` and its `reason` on one line with the fold of the writer (`one_line`), and an entry with a group number SHALL keep no reason. So the plan reader SHALL read back each entry of a rendered plan with the same criterion, group and reason, for a criterion and a reason that each hold a comma.

#### Scenario: A group entry with a reason
- **WHEN** the reply maps "A test: a draft with a failed check backs off, and the test holds the interval." to group 1 with the reason `""` or "Group 1 adds the test."
- **THEN** the entry has no reason, and `read_back_problems` gives no problem for `criteria`

#### Scenario: A criterion with a line break
- **WHEN** an entry of the reply holds a criterion with a line break, two spaces or U+FEFF between its words
- **THEN** the entry holds the criterion on one line with one space between the words, as the line of `## Criteria` does

#### Scenario: A pending-person criterion that holds a comma
- **WHEN** the reply maps a pending-person criterion that holds a comma and no final full stop, with a reason
- **THEN** the entry holds that criterion and that reason, and `read_back_problems` gives no problem for `criteria`

### Requirement: Refine design kept in stage plan
When the issue body holds a refine block with at least one `Chosen` or `Rejected` line, `check_proposal` SHALL refuse a plan whose `decisions` or `rejected` list is empty.

#### Scenario: Refine block with decisions and alternatives
- **WHEN** the issue body holds a refine block with two `Chosen` decisions and one `Rejected` alternative, and the plan holds no decision and no rejected alternative
- **THEN** `check_proposal` returns problems for the missing decisions and rejected alternatives

#### Scenario: Plan with decisions and alternatives
- **WHEN** the issue body holds a refine block with two `Chosen` decisions and one `Rejected` alternative, and the plan holds one decision and one rejected alternative
- **THEN** `check_proposal` returns no problem for the decisions and rejected alternatives

### Requirement: The refine block starts and ends at an HTML block marker
The stage job SHALL cut the refine block from the body only at a start marker and an end marker that CommonMark parses as an HTML block each, and SHALL read no block from a start marker with no end marker. A marker that a person quotes in a code span, a code block or a paragraph SHALL stay in the text that the job reads.

#### Scenario: A body that quotes both refine markers
- **WHEN** a body quotes the refine start marker and the refine end marker in code spans, holds an acceptance criterion between them, and holds a bullet that names a path between them under another heading
- **THEN** `acceptance_criteria` returns that criterion, `refine_decisions` returns no decision, and `requirement_lines` returns the path of that bullet as a requirement line

#### Scenario: A real refine block is cut
- **WHEN** a body holds a refine block whose start marker and end marker are each an HTML block on a line of its own, with a `Chosen` line inside
- **THEN** `refine_decisions` returns that decision and the acceptance criteria outside the block are read

#### Scenario: A start marker with no end marker
- **WHEN** a body holds a refine start marker as an HTML block on a line of its own, then a `Chosen` line and an acceptance criterion, and no end marker
- **THEN** `refine_decisions` returns no decision, and `acceptance_criteria` returns that criterion

### Requirement: Stage criteria stop at job block markers
`acceptance_criteria` in `src/devops_cli/roadmap/stage/stage_criteria.py` SHALL end an open `Acceptance criteria` heading at any top-level job block marker (`block_marker_of`), so Covers and Lacks items inside an alternatives block do not become criteria or trigger missing-criterion refusals in `criterion_problems`.

#### Scenario: Alternatives block follows a person's criteria list
- **WHEN** `acceptance_criteria(body)` reads a body with two items under `Acceptance criteria` followed by `<!-- devops-roadmap-alternatives:start -->` and a `Lacks:` list
- **THEN** `acceptance_criteria(body)` returns only the two person items and `criterion_problems` does not require mapping the `Lacks:` items

### Requirement: One reader reads the criteria of tasks.md
The plan reader SHALL read the `## Criteria` section of `tasks.md` with one public reader, `read_criteria`, and `read_change` SHALL call it. The implement step SHALL read the criteria of `tasks.md` with `read_criteria` in place of a split of its own.

#### Scenario: A pending-person bullet that holds a comma
- **WHEN** a test gives `read_criteria` a criteria section whose pending-person bullet holds one JSON object with a criterion that holds a comma and a reason
- **THEN** `read_criteria` gives one entry whose criterion and reason are the two texts of that object

#### Scenario: The implement step reads the same criteria
- **WHEN** the implement step reads the criteria of a plan
- **THEN** the entries equal the entries that `read_criteria` gives for the same text
