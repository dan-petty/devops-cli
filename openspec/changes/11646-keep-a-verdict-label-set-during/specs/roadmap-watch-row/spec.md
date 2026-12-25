# Spec Delta

## ADDED Requirements

### Requirement: A stop for a verdict label that disagrees with the record
Where the reviews gate the ready mark, the watch row SHALL give a stop for the reviews of a head whose verdict label disagrees with the review record of that head the class `verdict_label_mismatch`, and SHALL NOT give it `no_change_in_fix`. The record and the label disagree when the record names the head of the pull request with its verdict, and the verdict labels of the pull request are not exactly the label of that verdict.

#### Scenario: A draft holds a fix label and a mergeable record
- **WHEN** a test of the watch row runs for a delivery draft with the label `verdict/fix-implementation` and a review record of its head that says mergeable
- **THEN** the item is Blocked with the class `verdict_label_mismatch` and no `no_change_in_fix`, and the one stop comment names the label and the record

### Requirement: A mismatch stop names the label, the record and the action
The stop comment of a verdict label that disagrees with the review record SHALL name the verdict label that the pull request holds, the verdict of the record, and the action that a person takes: set the verdict label that the record names, or comment `implement: retry` so that the head gets new reviews.

#### Scenario: The stop comment tells the person what to do
- **WHEN** a stop comment of the class `verdict_label_mismatch` is written for a draft
- **THEN** its text names the label of the pull request, the verdict of the record and the command `implement: retry`
