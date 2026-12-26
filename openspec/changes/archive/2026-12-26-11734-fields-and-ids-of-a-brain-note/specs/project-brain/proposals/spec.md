# Spec Delta

## MODIFIED Requirements

### Requirement: The proposal id is a hash of the scope, the identifier and the rev
The proposal id SHALL be the first 16 hex characters of the hash of the scope, the identifier, the rev and the names that a verdict gives (`target_rev`, `other`, `other_rev`). The id SHALL NOT depend on the time or the name of a person. It SHALL NOT depend on the title, except for a note. Two sends of the same text with the same scope and identifier SHALL give one id and one pending field.

#### Scenario: Two identical sends
- **WHEN** a test sends the same text twice with the same scope and identifier
- **THEN** both calls give one proposal id, the first gives `pending` and the second gives `known:pending`, and the store holds one pending field

#### Scenario: One verdict on two texts
- **WHEN** a test sends the curator op `approve` for one entry two times with one `target_rev`, and once with another
- **THEN** the first two sends give one id, and the third gives another id

## ADDED Requirements

### Requirement: A note keeps its entry under its name, harness and repository
The identifier of a note SHALL be the hash of the client, the harness, the repository of the note and its origin key. The rev of a note SHALL cover its title, its kind, its security class and its body. A repository that `service.repos` does not hold SHALL get the refusal `rights`.

#### Scenario: A new title
- **WHEN** a test sends two notes with one origin key, one body and two titles, and accepts them
- **THEN** the store holds one entry with the later title

#### Scenario: One name in two places
- **WHEN** a test sends one origin key from two harnesses, and from two repositories to the owner scope
- **THEN** each pair gives two entries

### Requirement: A write to the owner scope and a note of an adapter arrive as private
The store SHALL set `gate_private` for each workstation proposal to the owner scope and for each note that names an adapter, also when the caller does not send `private_source`. Each other write SHALL keep its rule.

#### Scenario: Public session and public text
- **WHEN** a session of a public repository sends one public text to the owner scope, as a memory note, and with no option of a note
- **THEN** the first two pending records hold `gate_private` true, and the third holds false

### Requirement: A caller sets the security class and never clears it
A note with the security class SHALL get the mark `security` and `gate_private` true, as a text with a word of that class does. The entry SHALL keep the class, the mark and `gate_private` when a later proposal does not name the class.

#### Scenario: A later text with no class
- **WHEN** a test accepts a note with the class and then accepts a new body for it, as a note with no class and as `brain update`
- **THEN** the entry holds the new body, the mark `security` and `gate_private` true
