# Proposal: #11607

## Why
Chart.js 4.6.4 calls a method with the name `local`. The rule `local-network-name` of `.gitleaks.toml` reads `e.local()` in the packaged copy as a host name (#11607). So the commit hook refuses the copy, and the Renovate update #11602 cannot get its build.

## What Changes
- `.gitleaks.toml`: one more allowlist of the rule `local-network-name` names the one file `src/devops_cli/roadmap/project_review/assets/vendor/chart.umd.min.js`.

The change fits one pull request.

## Capabilities
- `ci-gitleaks`: the requirement of the `.local` rules names the copy of Chart.js.

## Impact
Each other rule still reads the file, and the rule still reads each other file. No private host name of this repository can be in the copy: `make web-ui-check` compares it with the npm package in the required check `Semantic PR title`.

## Feasibility
gitleaks 8.30 reads several `[[rules.allowlists]]` tables for one rule, and `.gitleaks.toml` has two for this rule already. A scan of the copy of Chart.js 4.6.4 gives one finding with the config of `main` and none with the change.

## Existing Tool Considered
The change configures gitleaks. It adds no code and deletes none.
