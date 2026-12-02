## ADDED Requirements

### Requirement: One reader reads the criteria of tasks.md
The plan reader SHALL read the `## Criteria` section of `tasks.md` with one public reader, `read_criteria`, and `read_change` SHALL call it. The implement step SHALL read the criteria of `tasks.md` with `read_criteria` in place of a split of its own.

#### Scenario: A pending-person bullet that holds a comma
- **WHEN** a test gives `read_criteria` a criteria section whose pending-person bullet holds one JSON object with a criterion that holds a comma and a reason
- **THEN** `read_criteria` gives one entry whose criterion and reason are the two texts of that object

#### Scenario: The implement step reads the same criteria
- **WHEN** the implement step reads the criteria of a plan
- **THEN** the entries equal the entries that `read_criteria` gives for the same text

## MODIFIED Requirements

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
