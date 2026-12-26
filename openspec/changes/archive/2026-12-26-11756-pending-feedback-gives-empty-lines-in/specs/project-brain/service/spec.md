## ADDED Requirements

### Requirement: A start digest holds a pending proposal only when its op carries text
A workstation start digest SHALL add a pending proposal of the client only when its `op` is in `CONTENT_OPS` (`add` or `update`), beside the visibility rule that the digest already applies. The op filter SHALL apply to the start digest only: `devops brain show` SHALL return a pending feedback proposal of the caller, marked `pending`.

#### Scenario: Pending feedback proposals give no digest line
- **WHEN** a test writes a pending `confirm`, `stale`, `wrong` and `tombstone` proposal of the client `ws-1` from the harness Claude Code and runs `devops brain digest --harness kilo --json`
- **THEN** the digest holds no `proposal:` line for any of the four

#### Scenario: Pending content proposals stay in the digest
- **WHEN** a test writes a pending `add` proposal and a pending `update` proposal of the client `ws-1` from the harness Claude Code and runs `devops brain digest --harness kilo --json`
- **THEN** the digest holds one `proposal:` line for each of the two, and each line carries its title and its body

#### Scenario: A pending feedback proposal stays readable by its own client
- **WHEN** a test writes a pending `stale` proposal of the client `ws-1` and reads `proposal:<id>` with `devops brain show proposal:<id> --json` as `ws-1`
- **THEN** the show returns the proposal, marked `pending`, and the start digest of another harness of `ws-1` holds no line for it
