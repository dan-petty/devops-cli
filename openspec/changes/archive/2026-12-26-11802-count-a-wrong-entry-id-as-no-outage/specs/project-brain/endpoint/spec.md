## ADDED Requirements

### Requirement: The outcome of a call tells a mistake of the client from a failure
The endpoint SHALL count a call as `missing` when its command exits 66, and as `refused` when the contract or an argument is wrong or the command exits 2. It SHALL count each other failure, also a store that does not answer and a timeout, as `error`. It SHALL read the exit code and not the text.

#### Scenario: An entry that the brain does not hold
- **WHEN** a client calls `brain_show` with an unknown id of each form while the store answers
- **THEN** the outcome is `missing`, and the client gets the text `holds no entry` as an error

#### Scenario: The store does not answer
- **WHEN** the store is down and a client calls `brain_show`, `brain_list` and `brain_digest`
- **THEN** the outcome of each call is `error`, and the text names the brain store and no missing entry

#### Scenario: A wrong argument
- **WHEN** a client sends no id, an unknown argument, an option as the id, an unknown field, no repository, or a repository with no owner
- **THEN** the outcome is `refused`

### Requirement: An answer that is no JSON object counts as an error
The endpoint SHALL count the answer of a brain tool that is no JSON object as `error`. The client SHALL still get the text under the key `output`.

#### Scenario: A text and no JSON
- **WHEN** the command of `brain_list` exits 0 and prints a text, a JSON list, `null` or nothing
- **THEN** the outcome is `error`, and the answer holds the key `output`
