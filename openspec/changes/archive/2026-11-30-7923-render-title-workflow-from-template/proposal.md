# Proposal: render the title workflow from the template (#7923)

## Why

The repository template of `dan-petty/github-workflows` owns `.github/workflows/pr-title.yml` and `.github/labels.yml` (#7923). This repository holds a hand-written version of each file, so a template update conflicts. The update #7914, from v0.2.0 to v0.3.2, had conflicts in `pr-title.yml` and `release.yml`, and a person closed it without a merge. Release v0.4.0 of the library passes static title scopes from the Copier answer `scopes` to its title workflow. So the template can render both files with no local change.

## What Changes

- The new file `.github/workflows/pr-checks.yml`, which this repository owns, holds the jobs `Semantic PR title` and `Plan Check`. Each job keeps its name, condition, permissions and steps.
- `copier update` moves the template to v0.4.0 with the answers `scopes`, `scope_descriptions` and `extra_labels`. `.github/workflows/pr-title.yml`, `.github/labels.yml`, `github/repository.yaml` and `.copier-answers.yml` are renders. The file `pr-title.yml` calls the library title workflow, so the check `PR title / Semantic PR title` appears next to the local check.
- `.github/workflows/release.yml` keeps the text of this repository.
- The finding issue titles read `.github/labels.yml` with the reader that intake uses. Their private reader knew only the mapping form, so with the list form of the render each `feat` title would lose its scope. A labels file that is no label list now stops them with an error that names the file.
- `.github/labels.yml` holds no `removed` list. The label sync still deletes the labels of such a list. The change deletes no label.
- The specs, the documents and one docstring name the new files.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pull-request-form`: two title checks hold the scopes, and one takes them from the Copier answer.
- `roadmap-plan-check`: the job `Plan Check` is in `pr-checks.yml`.
- `github-labels`: the labels file no longer holds a `removed` list.
- `roadmap-finding-issues`: a finding title reads the labels file in the list form.

## Impact

- The required check `Semantic PR title` of the ruleset of `main` keeps its name. No ruleset step is necessary for the merge.
- Each pull request into `main`, also the release pull request, gets one more job, the library title check.
- The shared Renovate preset stops the `github-actions` updates of the library pin in `pr-title.yml`. The Copier update moves that pin.
- A new scope needs `copier update` and, in the same pull request, a line in the list of `pr-checks.yml`.
- The ten labels of the old `removed` list stay on GitHub until a person deletes them.
- Each template update conflicts in `release.yml`, and the local file stays.
- The change fits one pull request.

## Feasibility

Read and run on 2026-11-30 with Copier 9.19.1 and the tag v0.4.0 of the library (commit `7af43311163a85115014ed2cefa152470f5b1cce`).

- A render with the new answers gives 51 labels, equal in name, color and description to the 51 labels of `.github/labels.yml` on `main`.
- The input `scopes` of the rendered `pr-title.yml` holds 48 scopes, equal to the 48 scopes of the job on `main`.
- The library job uses the same action commit and the same `subjectPattern` `^.{1,60}$`.
- `uvx copier@9.19.1 update --vcs-ref v0.4.0` in a scratch clone gave conflicts only in `.github/labels.yml`, `.github/workflows/pr-title.yml` and `.github/workflows/release.yml`.
- In a scratch clone of the new tree, `copier update` to a local test tag, which changed `pr-title.yml`, `labels.yml` and `release.yml` of the template, gave a conflict only in `release.yml`.
- In a scratch clone, the command with `--vcs-ref=:current:` and one new scope changed only `.copier-answers.yml`, `labels.yml` and `pr-title.yml`.
- `uv run devops gh api repos/dan-petty/devops-cli/rulesets/21466414` lists the required checks `Static Analysis`, `Tests & Coverage` and `Semantic PR title`.
- The shared preset `github>dan-petty/infra//renovate/base` disables the `github-actions` manager for `dan-petty/github-workflows` in `pr-title.yml` and `release.yml`.

## Existing Tool Considered

Copier and the repository template of `dan-petty/github-workflows` cover the need, and the change builds nothing. It deletes the private YAML reader of `src/devops_cli/roadmap/finding_issues.py` in favor of `declared_label_names`, through the checkout read that `devops pr describe` already had.
