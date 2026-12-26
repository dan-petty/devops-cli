## MODIFIED Requirements

### Requirement: Brain show reads one entry with its sources
The brain show command SHALL print one entry that the caller may read, with the URL of each reference, as JSON when `--json` is set. It SHALL take the id forms `item:<n>`, `entry:<id>` and `proposal:<id>`. An unknown id and an id that the caller cannot read SHALL give the same `not found` answer and exit code 66. A store that does not answer SHALL give the error of the store and exit code 1.

#### Scenario: Show one entry
- **WHEN** A test stores one entry with two references in the fake tier and runs the brain show command with the id of the entry.
- **THEN** The command exits 0 and prints the verdict, the time of the check and the two reference URLs.

#### Scenario: Show a proposal
- **WHEN** A test stores a pending proposal of `ws-1` and runs the brain show command with `proposal:<id>` as `ws-1` and then as `ws-2`.
- **THEN** The run as `ws-1` prints the proposal marked `pending`, and the run as `ws-2` prints the same `not found` answer as for an unknown id.

#### Scenario: Unknown and unreadable ids look the same
- **WHEN** A test runs the brain show command with an unknown `entry:<id>` and then with the id of a private entry that the caller cannot read.
- **THEN** Both runs print the same `not found` text and exit with code 66.

#### Scenario: The store does not answer
- **WHEN** the store is down and a test runs the brain show command with an id that it holds and with one that it does not hold
- **THEN** both runs exit 1 and name the brain store, and none says that the entry is missing
