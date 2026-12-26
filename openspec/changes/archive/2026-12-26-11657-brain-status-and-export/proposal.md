# Proposal: #11657

## Why

A person cannot see if a workstation uses the brain endpoint. A read of a workstation with no URL gives an empty tier, and the line that sets the URL is in the docs only. After an outage, each command waits 60 seconds before it asks again, also when the endpoint is already back. No command gives the whole entries, so a person cannot take the brain to another tool.

## What Changes

- `devops brain status` tells if the URL is set and if the endpoint answers, with the contract and the highest record schema. With no URL it prints the line that sets it, with the domain of `k8s.domain`.
- `status` sends its call while the breaker is open, and warns when the hook `gitleaks-domain` has no private rule file.
- `devops brain export` prints each durable entry that the session may read as one JSON line, with the field names of the store. They follow the Open Memory Protocol where it has a name (#9643).
- `brain list` gets the field `record`, which holds the whole entry, and a page ends before its rows pass 1,000,000 characters.

## Capabilities

### Modified Capabilities

- `project-brain/service`: the two commands, the field `record`, the size of a page, and the call of `status` while the breaker is open.

## Impact

- Source: `src/devops_cli/commands/brain.py`, the new `src/devops_cli/roadmap/brain_status.py`, `src/devops_cli/roadmap/brain_client.py`, `src/devops_cli/roadmap/brain_durable.py` and `src/devops_cli/security/gitleaks.py`.
- `brain export` against an endpoint of an older release exits 1, because that release does not know the field `record`. `brain status` works with both.
- The contract stays 1, and a client that does not ask for `record` gets the same rows as before.
- No setting, metric or manifest changes.

## Feasibility

**Premise verdict:** holds

The code was read on 2026-12-26 at 8731e4bd0, the head of #11734 and #11735.

- **The contract comes with a tool answer only.** The health route of the endpoint names no contract, so `status` calls `brain_list` with one row.
- **`brain list` has no field with the body**, so an export needs the new field or one `brain show` for each entry. `brain list --own-ids` (#11735) gives ids only.
- **The store took its field names from the protocol** (#9643), so an export maps no field.
- **The search for the private rule file is in `.pre-commit-config.yaml` as shell code.** No function of the package does it.

## Existing Tool Considered

The client of #9694 sends the calls, and pybreaker keeps the breaker. `devops store backup` copies the whole store with its private entries and needs access to the cluster, so it does not replace an export with the rights of the session. Build cost: about 250k tokens and 3 agent-hours. Internal code deleted: none.
