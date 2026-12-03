# Proposal: #8317

## Why

A review of #8243, #8257 and #8260 found exceptions that the person-to-agent rewrites left wrong or incomplete (#8317).

- The merge line of `AGENTS.md` and of the template `AGENTS.md.j2` lists 3 of the 7 things that a person keeps. The template goes to every repository that `devops ai agents` writes.
- `SECURITY.md` lets an agent dismiss a code scanning alert as `used in tests` at any severity, and the spec `trivy-config-alerts` names the owner as the judge of a CRITICAL alert. Both disagree with the text of "Who judges, and in what time".
- `SECURITY.md` says "both reviews" with no name for them, and it says a second agent checks a unit that an agent adds to a list of the infra repository, where a person merge is the control.
- `k8s/README.md` does not say that a person rotates an exposed credential.
- `docs/guidelines/production-readiness.md`, `docs/roadmap/plan-check.md` and `SECURITY.md` disagree on who applies a change of required checks. `devops tf converge` refuses it for another repository until #8227.
- The `person` kind of the refine reply prompt and the revoke notice of `devops ssh rotate` do not keep the rotation of an exposed credential for a person.

## What Changes

- The line about who merges names the 7 exceptions, links `SECURITY.md#agent-steps` and gives 1 retry, in `AGENTS.md` and in the template.
- `SECURITY.md` allows a dismissal of any severity only as `false positive`, `used in tests` only for MEDIUM or LOW, a review before the dismissal of a HIGH or CRITICAL alert, and at most 10 dismissals in a run. The spec says the same.
- The 3 documents on required checks say that the command refuses the change until #8227 and a person applies it.
- The `person` kind names the rotation of an exposed credential, a risk accepted past 14 days, a forced drain and the provider spend limit. The revoke notice applies to a rotation by age.
- The ADR bodies stay as they are. ADR 0035, 0041 and 0046 already hold a Status History line of 2026-12-03 (#8243).

## Capabilities

- `trivy-config-alerts`: the policy of the judge and the dismissal.
- `roadmap-refine/proposal`: the `person` kind.

## Impact

Text only, plus the tests that pin the texts. One pull request holds all of it.
