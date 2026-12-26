## ADDED Requirements

### Requirement: A qualified reference names its issue by the number
A list item or a paragraph of a Dependencies section that names an issue as `owner/name#N` SHALL give no quoted title, as one that names `#N` does.

#### Scenario: A qualified reference with a title beside it
- **WHEN** the Dependencies section of a New item holds `- owner/name#7 "feat(infra): the node".`, `service.repos` holds `owner/name`, and no issue of this repository has the title
- **THEN** the round has no job failure `dependencies`, and the item waits for `owner/name#7` only

#### Scenario: An issue of this repository has the same title
- **WHEN** an open issue of this repository has the title of that list item
- **THEN** the item does not wait for the issue of this repository
