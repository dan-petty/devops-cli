## MODIFIED Requirements

### Requirement: The model proposes rejected and the job confirms it

The reply MAY hold `adr` naming the ADR rejecting a `covers` or `partly` tool. Unless the tool is the item's own repository, the job SHALL give `rejected` before testing the inventory when an ADR in `decisions` has a non-chosen, non-deferred (`deferred until <condition>.`) `Considered Options` title naming the tool as its subject, ignoring link targets, prepositions, methods, and qualifiers. The block SHALL name the ADR and keep the tool URL.

#### Scenario: Temporal and a fixture ADR

- **WHEN** ADR 9001 holds the options line "Temporal and Hatchet: rejected." in strong emphasis, and the reply gives `covers` for `https://github.com/temporalio/temporal` with `adr` 9001
- **THEN** the check has the verdict `rejected`, and its block holds the tool URL and names `ADR 9001`

#### Scenario: The record

- **WHEN** a run with `--confirm` writes that check
- **THEN** the job record holds the verdict `rejected` and the tool URL
- **AND** the counter `devops_cli_roadmap_alternatives_total` has a point with the `verdict` `rejected`

#### Scenario: The display name of the tool

- **WHEN** ADR 9001 says "DBOS Transact in-process (runner-up): rejected for now.", the tool is `dbos-inc/dbos-transact-py`, and the reply gives `tool_name` "DBOS Transact" and `adr` 9001
- **THEN** the check has the verdict `rejected`

#### Scenario: A rejected tool that the item names

- **WHEN** the job confirms `adr` 9001 and the body of the item names the tool too
- **THEN** the check has the verdict `rejected`

#### Scenario: An ADR that adopts the tool

- **WHEN** an ADR names OpenSpec in its chosen option and in two options that say "rejected", and the reply gives `covers` for `https://github.com/Fission-AI/OpenSpec` with `adr` of that record
- **THEN** the check has the verdict `covers` and no ADR

#### Scenario: An unmarked rejected option

- **WHEN** ADR 0061 has an option that rejects `containers/bubblewrap` and no chosen or adopted option names it
- **THEN** the check has the verdict `rejected` and names ADR 0061

#### Scenario: The census replay

- **WHEN** the test reads ADR 0061 for bubblewrap (`True`) and deferred gVisor and agent-sandbox controller (`False`), ADR 0024 for IBM Carbon and GitHub Primer, ADR 0052 for APScheduler 4, and ADR 0049 for Argo Events
- **THEN** ADR 0061 rejects bubblewrap and does not reject deferred gVisor or agent-sandbox controller, and ADRs 0024, 0052, and 0049 reject their tools
- **AND** ADR 0005 gives `False` for `github/codeql`

#### Scenario: A deferred option

- **WHEN** ADR 0061 names `kubernetes-sigs/agent-sandbox` only in a `deferred until <condition>.` option
- **THEN** ADR 0061 returns `False` for `kubernetes-sigs/agent-sandbox`

#### Scenario: ADR 0041 defers Mastercard/restapi

- **WHEN** `rejects()` inspects ADR 0041 for `Mastercard/restapi` and `restapi`, whose `Considered Options` item states `deferred until`
- **THEN** `rejects()` returns `False`

#### Scenario: Rejected option still counts beside deferred option

- **WHEN** an ADR holds a `deferred until` option for `Tool A` and a `rejected` option for `Tool B`
- **THEN** `rejects()` returns `False` for `Tool A` and `True` for `Tool B`
