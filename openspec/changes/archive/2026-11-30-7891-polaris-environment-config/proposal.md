# Proposal: #7891

## Why
`devops k8s audit` runs Polaris with its default checks only, so a cluster cannot record which checks do not fit it, and real findings are hard to see (#7891).

## What Changes
- `devops k8s audit` takes `--k8s-dir`, as `devops k8s lint` does, and finds the environment tree the same way.
- When the repository that holds the tree has `.polaris.yaml`, Polaris reads it merged with its default checks, and the audit names the file.
- With no environment tree, or no file, the audit runs the Polaris defaults, as before.
- The sandbox binds the file read-only, and the record of the run holds its digest.
- The agent tool `scan_polaris` runs the defaults.

## Capabilities
- Modified: `k8s-audit`.

## Impact
An environment relaxes or tightens its audit with one file of its own repository. devops-cli holds no check of any environment.

## Feasibility
Confirmed on 2026-11-30 with Polaris 10.2.7: `polaris audit --config <file> --merge-config` kept each check that the file did not name, applied a check set to `ignore`, and let a `customChecks` entry replace a default check of the same name.

The change fits one pull request.

## Existing Tool Considered
Polaris reads and merges a config file itself. The change names the file and binds it. It deletes no code.
