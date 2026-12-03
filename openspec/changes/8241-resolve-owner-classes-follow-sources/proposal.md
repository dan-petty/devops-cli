# Proposal: #8241

## Why

`OWNER_ONLY_CLASSES` of `src/devops_cli/roadmap/resolve.py` sends a question to the owner (`QuestionClass.OWNER`) when it matches a class. The classes `secrets`, `repository settings`, `hardware` and `hosts` quote lines of `AGENTS.md:21` and `CONTRIBUTING.md` that #8243 replaced on 2026-12-03 (#8241). The owner decision of that day gives an agent the rotation of a credential whose value stays hidden, a repository setting through `devops tf converge` and a homelab node through `devops infra` (`SECURITY.md`, section "Agent Steps").

So the test `test_each_owner_only_class_quotes_a_source_in_force` fails on `main` for 4 classes, and resolve still gives the owner each question about a secret, a ruleset or an SSH host.

## What Changes

- The class `secrets` becomes `secret values`: a value that an agent would see, or a credential that someone printed, pasted or committed. It quotes "sees a secret value" of `AGENTS.md:21`.
- The class `repository settings` goes. A setting is an agent step.
- The class `hosts` becomes `config edits`: an edit of `config.yaml`. It quotes the "Decide and Report" line of `CONTRIBUTING.md`.
- The class `hardware` quotes "works on hardware" of `AGENTS.md:21`.
- The output of `devops roadmap resolve` changes, so the spec `roadmap-resolve` gets a delta.

## Capabilities

- `roadmap-resolve`: the owner-only classes and their quotes.

## Impact

A question about an unexposed rotation, a repository setting or a homelab node is `ANSWERABLE`, so resolve records an answer for it and does not wait on the owner. The change fits one pull request.

## Feasibility

`uv run pytest tests/roadmap/test_roadmap_resolve.py` on the base fails 4 cases of `test_each_owner_only_class_quotes_a_source_in_force`: the quotes "changes secrets, repository settings and hardware" and "a merge, a secret, a setting, a host or a release" are not in `AGENTS.md` or `CONTRIBUTING.md`. The CI run 47145242475 of `main` fails with the same 4 cases.

## Existing Tool Considered

No tool applies: the change is a table and a set of patterns of the question resolver.
