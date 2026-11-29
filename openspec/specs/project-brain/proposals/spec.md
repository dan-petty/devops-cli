# project-brain/proposals Specification

## Purpose

The pending brain proposals that an agent writes through the brain command group or the MCP brain domain, and the accept step of the brain upkeep that refuses or accepts each one with a reason in the brain events.

## Requirements

### Requirement: A proposal records its author, time, sources and scope
A brain proposal SHALL hold its title, its body, its author, the time it was written, its source links and the scope of its repository, and its state SHALL start as `pending`.

#### Scenario: Write a proposal
- **WHEN** A test runs the brain add command with `--json` over a fake tier and one source link.
- **THEN** The pending record holds the author, a time, the source link and the scope of the repository, and its state is `pending`.

### Requirement: The accept step refuses an unsourced proposal with a reason
The accept step SHALL refuse a pending proposal with no source link, SHALL write the state `refused`, and SHALL write the reason to `brain-events`.

#### Scenario: Upkeep refuses an unsourced proposal
- **WHEN** A test runs the accept step on a pending proposal with no source link.
- **THEN** The state is `refused`, `brain-events` holds a reason, and no insight entry is written.

### Requirement: An accepted proposal gets its durable copy
The accept step SHALL write an accepted proposal as an insight entry of the brain index with its source links, and SHALL write the state `accepted` and the reason to `brain-events`.

#### Scenario: Upkeep accepts a sourced proposal
- **WHEN** A test runs the accept step on a pending proposal with one source link.
- **THEN** The state is `accepted`, `brain-events` holds a reason, and an insight entry holds the body and the source link.

### Requirement: A brain write refuses a secret
A brain add or update MUST refuse a title or a body that the secret detector changes, and MUST write no key.

#### Scenario: Add with an access key id
- **WHEN** A test runs the brain add command with a body that holds an access key id in the documented example form, which the test builds at run time.
- **THEN** The command exits nonzero and the fake tier holds no proposal.
