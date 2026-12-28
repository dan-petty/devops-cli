# Proposal: #11998

## Why

The pin of `.github/workflows/pages.yml` stays at v0.27.1 of dan-petty/github-workflows, although the other callers of this repository moved on. The shared preset turns the update of six caller files off, because the repository template renders them and the Copier update moves their pins. The template does not render `pages.yml` for this repository: `docs/SDLC.md` describes the triggers that this repository gives the file. So no manager moves this pin (dan-petty/github-workflows#344).

The render of the template is at v0.25.0. The update to v0.28.2 deletes `github/repository.yaml`, because Terraform owns the settings of the repository (dan-petty/github-workflows#11, dan-petty/github-workflows#345).

## What Changes

- Take the Copier update of the template from v0.25.0 to v0.28.2. It moves the pins of `labels.yml`, `private-data.yml` and `release.yml`, removes the answers `code_coverage` and `required_checks`, and deletes `github/repository.yaml`.
- Add one rule at the end of `packageRules` in `.github/renovate.json`. It turns the update of dan-petty/github-workflows in `.github/workflows/pages.yml` on again.
- Move the pin of `pages.yml` from v0.27.1 to v0.28.2.
- The change has no spec delta and sets `skip_specs: true`. It alters no command, option, message or manifest. The requirement "Every pin of the repository has a Renovate manager" of `release-concurrency-and-renovate` already asks for the rule, and the change repairs the one pin that did not meet it.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Config: `.copier-answers.yml`, `.github/renovate.json`.
- Workflows: `.github/workflows/labels.yml`, `pages.yml`, `private-data.yml`, `release.yml`. Only the pins change. The triggers, permissions and inputs stay.
- Removed: `github/repository.yaml`. No command and no workflow of this repository reads it.
- No change to source, tests, settings or dependencies.

## Feasibility

**Premise verdict:** holds

- `renovate/base.json` of dan-petty/github-workflows sets `enabled: false` for `pages.yml`, and its description says that a repository with its own file turns the manager on again in its `.github/renovate.json`.
- The history of `pages.yml` shows the last move of the pin on 2026-12-26 at 02:26 UTC to v0.27.1. The preset got its rule for `pages.yml` at 06:06 UTC of that day (dan-petty/github-workflows#346). The callers that Renovate moves, such as `lint.yml`, are at v0.28.2.
- `git diff v0.25.0 v0.28.2` in dan-petty/github-workflows shows no change of an input, a permission or a job in the five called workflows that this change moves. `release.yml` changes the text of one error message, and `private-data.yml` and `pages.yml` change the image of their jobs.
- `git grep -n 'github/repository.yaml'` finds the name in `CHANGELOG.md`, in ADR 0035, in two specs and in one test. The changelog and ADR 0035 are records: ADR 0035 holds a past decision that ADR 0041 replaced. The spec `docs-code-span-paths` and the test use the name as test data. The spec `repos-onboard/cli` says that the command reads no such file. Each text stays true.

## Existing Tool Considered

Copier renders the template and Renovate moves the pins. Both are in use, and the change only configures them. Cost to keep: none.
