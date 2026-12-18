# Proposal: #10498

## Why

`devops repos onboard` (#10498) opens template pull requests in a repository that takes no template file. ADR 0063 makes `dan-petty/devtools` such a leaf: no Copier template and no reusable workflow callers. The pull request of row 9 adds workflows that call reusable workflows there.

## What Changes

A new setting, `github.leaf_repositories`, names each leaf repository. For such a repository, rows 9 and 11 are `skipped`, and row 10 adds no check of the baseline ruleset that a rendered workflow reports. The Service runs the same rows, so its round opens no template pull request there. The behavior of a command and of a service changes, so the change has a spec delta.

The change fits one pull request.

## Capabilities

`repos-onboard/cli`: one new requirement, and one changed requirement for the checks of row 10.

## Impact

The list is empty by default, so no repository changes until a configuration names it. A deployment of the Service sets the list in `devops-cli-config-overrides`. A template pull request that is open before that stays open until an agent closes it.

## Feasibility

Confirmed on 2026-12-17. `src/devops_cli/github/onboard/run.py` skips rows 9 and 11 only for `github.template_repository`. An open template pull request of `dan-petty/devtools` adds `.github/workflows/labels.yml`, `pre-commit.yml` and `private-data.yml`. The new tests failed before the change: a leaf repository got a tree, a commit, a branch and a pull request.

## Existing Tool Considered

Copier renders the template and holds no list of repositories that must not get it. The exemption belongs to the onboard command. The change reuses the skip of the template repository and `unreported_checks`. It deletes no code.
