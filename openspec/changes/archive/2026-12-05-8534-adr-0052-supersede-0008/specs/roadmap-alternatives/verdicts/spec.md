## MODIFIED Requirements

### Requirement: The model proposes rejected and the job confirms it

The reply MAY hold `adr` naming the ADR rejecting a `covers` or `partly` tool. Unless the tool is the item's own repository, the job SHALL give `rejected` before testing the inventory when an ADR in `decisions` has a non-chosen `Considered Options` title naming the tool as its subject, ignoring link targets, prepositions, methods, and qualifiers. The block SHALL name the ADR and keep the tool URL.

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

- **WHEN** ADR 0010 names OpenSpec in its chosen option and in two options that say "rejected", and the reply gives `covers` for `https://github.com/Fission-AI/OpenSpec` with `adr` 10
- **THEN** the check has the verdict `covers` and no ADR

#### Scenario: An unmarked rejected option

- **WHEN** ADR 0018 has an option that names `google/gvisor` and no chosen or adopted option names it
- **THEN** the check has the verdict `rejected` and names ADR 0018

#### Scenario: The census replay

- **WHEN** the test reads ADR 0018 for gVisor, bubblewrap, and agent-sandbox controller, ADR 0024 for IBM Carbon and GitHub Primer, ADR 0052 for APScheduler 4, and ADR 0049 for Argo Events
- **THEN** each ADR rejects its tool
- **AND** ADR 0005 gives `False` for `github/codeql`

#### Scenario: A deferred option

- **WHEN** ADR 0018 names `kubernetes-sigs/agent-sandbox` only in an option that it does not measure
- **THEN** ADR 0018 rejects `kubernetes-sigs/agent-sandbox`

### Requirement: The job drops a rejection that it cannot confirm
If the job cannot confirm the ADR of a reply, it SHALL drop the number, keep the verdict of the reply and write the check. It SHALL NOT refuse the reply for that reason. A reply with a verdict that names no tool SHALL keep its verdict.

#### Scenario: An ADR that the repository does not hold
- **WHEN** the reply gives `covers` with `adr` 99 and the repository holds no ADR 0099
- **THEN** the check has the verdict `covers` and no ADR, and refine asks its question

#### Scenario: An ADR that does not name the tool
- **WHEN** the reply gives `adr` 7 for a tool that the title and the options of ADR 0007 do not name
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR that a later ADR supersedes
- **WHEN** the reply gives `adr` 4, and ADR 0005 supersedes ADR 0004
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR that the cut left out
- **WHEN** the cut of `decisions` left out ADR 9001 and the reply gives `adr` 9001
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR with a verdict of no tool
- **WHEN** the reply gives the verdict `none` and `adr` 9001
- **THEN** the check has the verdict `none`
