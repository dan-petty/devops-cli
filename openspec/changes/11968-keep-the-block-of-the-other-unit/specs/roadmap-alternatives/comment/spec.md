# roadmap-alternatives/comment Specification Delta

## ADDED Requirements

### Requirement: A check writes its block into the body that the issue holds
A check SHALL read the body directly before its write. When the text that the check read is the same, it SHALL put its block in the present body. So a refine section that came during the check stays. A round and the `publish` phase of a pod SHALL do the same.

#### Scenario: Refine writes its section while the model works
- **WHEN** refine writes its wait section after the check read the item and before the check writes
- **THEN** the body holds the section and the block, and the record holds the verdict

### Requirement: A check whose item changed writes no result
A check whose text changed since the read SHALL write no block, no verdict and no comment. The same SHALL hold for a check whose write the store refuses before its `PATCH`. The check SHALL log one WARNING line that names the item, and no result line. It SHALL record no failed check, so the item stays due with no delay. An edit that the `PATCH` replaced is no such case: the check SHALL raise `RoadmapEditLostError`.

#### Scenario: Refine writes its section after the body check
- **WHEN** refine writes its wait section after the check compared the body and before the check writes
- **THEN** the body keeps the section, and the item gets no block, no verdict and no comment
- **AND** the record holds the check-in `changed`, and the next round takes the item

#### Scenario: A person edits the text during the check
- **WHEN** a person edits the body outside the job blocks while the model works
- **THEN** the check writes nothing, and the next round checks the new text

#### Scenario: A person edits the text in the moment of the write
- **WHEN** a person edits the body between the `GET` and the `PATCH` of the write of a check
- **THEN** the check ends with `RoadmapEditLostError`, and no line says that the job skipped the item
