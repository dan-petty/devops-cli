## ADDED Requirements

### Requirement: No alternatives check is due in the delay of a failed check
`due_jobs` SHALL leave out `Job.ALTERNATIVES` while the delay after a failed alternatives check holds the item, by the rule of the selection of the check. `devops roadmap explain <number>` SHALL then print the cause of the failure and the time of the next try, for an item that the selection can take.

#### Scenario: An item in the delay
- **WHEN** the check of an open New item failed 30 minutes ago with the class `provider`, and `explain_item` reads the item
- **THEN** `Explanation.due_jobs` does not hold `alternatives`, and the rendered output gives the class and the time 1 hour after the failure

#### Scenario: A claimed item
- **WHEN** the same item has the label `owner/agent`
- **THEN** the rendered output gives no time of a next try, because no round takes the item

#### Scenario: The delay ended
- **WHEN** `due_jobs` reads the item 1 hour after the failure
- **THEN** the result holds `Job.ALTERNATIVES`
