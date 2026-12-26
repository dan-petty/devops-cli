# Proposal: #11732

## Why

The privacy gate finds the private names of the installation with one private rule file. The design of #9643 keeps that file at `.data/gitleaks/domain.toml` on a workstation, where the hook `gitleaks-domain` reads it. The gate reads only the file of `roadmap.brain.private_rules_path`. That setting has no default, and no document tells a person to set it. So the local gate has no private rules on a workstation, and it does not say so. A public session then sends a text that names the configured domain with no `private_source`, and the private mark depends on the gate of the pod alone.

## What Changes

- With no value in `roadmap.brain.private_rules_path`, the gate reads the file that the hook `gitleaks-domain` reads. A set value stands alone.
- `devops brain status` prints the file whose rules the gate reads, or `none` with a warning that says how to repair it. The JSON has the field `gate_rule_file`.
- No test reads the private rule file of the workstation that runs it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/gate`: the file that the gate reads with no setting.
- `project-brain/service`: what `devops brain status` says of the gate.

## Impact

A write of a workstation that names the configured domain now has `private_source`. The jobs and the pod keep their behavior: the setting names their file, and a checkout of a job has no `.data/gitleaks/domain.toml`, because git ignores it. On a workstation with the file, `public_allowed` of the gate becomes true. An entry becomes public only with a review verdict in the store, and a workstation cannot send one.

## Feasibility

#11657 added `find_gitleaks_domain_config`, which finds the file as the hook does, with no process and no request. At the base commit, a test with a rule for `example.org` in that file sends `grafana.example.org` with no `private_source`.

## Existing Tool Considered

The change uses the gitleaks rule file and the lookup that the repository has. The alternatives check of the issue says the same: gitleaks reads the rules, and the gate gives the marks. The change adds no tool.
