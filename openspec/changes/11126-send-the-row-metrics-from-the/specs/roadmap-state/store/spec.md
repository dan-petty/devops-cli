## MODIFIED Requirements

### Requirement: The valkey-roadmap section says what a missing sentinel after a rollout means

The `A missing sentinel` bullet of the `valkey-roadmap` section of `docs/CLUSTER.md` SHALL state that a missing sentinel right after a rollout means that nobody set up the store, and that the key never existed.

#### Scenario: The sentence of the runbook

- **WHEN** an agent runs `git grep -n "missing sentinel right after a rollout" -- docs/CLUSTER.md`
- **THEN** the command prints one line, and that line is the `A missing sentinel` bullet of the `valkey-roadmap` section
