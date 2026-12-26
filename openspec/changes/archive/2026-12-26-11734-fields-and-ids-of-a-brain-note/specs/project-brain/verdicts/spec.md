# Spec Delta

## MODIFIED Requirements

### Requirement: No verdict makes a private entry public
The writer SHALL refuse `publish` unless the stored entry has `gate_private` false and no mark, the privacy gate finds nothing in any text of the entry, the private rule file holds a rule, and the caller names each repository of the entry as public: its scope, the repository of its note, and each repository of a link, an address or a reference (`owner/name#12`) in its text. The accept step SHALL take the visibility from GitHub, and an unknown visibility SHALL count as private.

#### Scenario: An entry with private data
- **WHEN** a test sends `publish` for an entry with `gate_private` true, with each mark, with a private host in its title, topic, link or variant, and with a private repository in a link, an address or a reference
- **THEN** each decision is `refused`, and each entry stays private

#### Scenario: No rule file or no visibility
- **WHEN** a test sends `publish` with no private rule file, for an entry of a private repository, and for one whose visibility GitHub does not give
- **THEN** each decision is `refused`, and each entry stays private

#### Scenario: A note of a private repository
- **WHEN** a test sends `publish` for an entry whose note comes from a private repository
- **THEN** the decision is `refused` with the rule `scope`, and the entry stays private

## ADDED Requirements

### Requirement: A verdict on a note needs the title that it judged
The rev of an entry of a note SHALL be the rev of the note. A verdict on an earlier title, kind or class SHALL be refused with the rule `changed`, also when the body did not change.

#### Scenario: A new title after the review
- **WHEN** a test accepts a note, accepts it again with only a new title, and sends `approve` with the first rev and then with the second
- **THEN** the first decision is `refused` with the rule `changed`, and the second is `accepted`
