## MODIFIED Requirements

### Requirement: The job leaves out a tracker
The job SHALL leave out an item that has open sub-issues or the label `type/epic`, and the plan SHALL give the reason. Its open sub-issues deliver it, so it gets no plan of its own. An item whose sub-issues are all closed is no tracker. The job SHALL read the test from `Item.is_tracker` on the model, and the refine job SHALL read the same property, so the two jobs give one answer for one item.

#### Scenario: A tracker under the default filter
- **WHEN** the roadmap holds a Ready item with the label `type/epic`, a Ready item with two open sub-issues and a Ready plain bug, and the command runs with no filter
- **THEN** the plan stages the plain bug only, and it names the tracker reason for the other two

#### Scenario: The two jobs read one tracker test
- **WHEN** an item has two open sub-issues or the label type/epic
- **THEN** the tracker test on the model is true, and the stage job leaves the item out with the tracker reason

#### Scenario: Only closed sub-issues
- **WHEN** a Ready item has one sub-issue and that sub-issue is closed
- **THEN** the tracker test on the model is false, and the stage job takes the item like a plain bug

#### Scenario: One open and one closed sub-issue
- **WHEN** a Ready item has two sub-issues and one of them is closed
- **THEN** the tracker test on the model is true
