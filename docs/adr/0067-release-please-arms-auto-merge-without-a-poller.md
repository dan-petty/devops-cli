---
status: accepted
date: 2026-12-11
decision-makers: [owner]
issue: 8548
tracker: 5233
supersedes: ["0050"]
body-hash: d6c34a55c83af1f6d2199dad56bf68648769b4df2a75f67f91e333ccf7f40142
---

# Release-please arms auto-merge without a scheduled poller

## Context and Problem Statement

[ADR 0050](0050-release-please-drafts-and-auto-merges-releases.md) kept both the push-triggered shared release workflow (`.github/workflows/release.yml`) and a scheduled poller (`.github/workflows/release-merge.yml` running `devops_cli.release.merge_candidate`). Because `release.yml` turns on auto-merge on every push to `main` first, the poller gated nothing while keeping duplicate static-guard code and a second workflow. Since `dan-petty/github-workflows` `v0.8.17` (`.copier-answers.yml` pins `v0.12.0`), the shared release workflow natively reads `hold-release` and leaves auto-merge off when present.

## Decision Drivers

- Keep version derivation, changelog generation, release PR updates, and auto-merge arming in `release-please` (`17.6.0`) and the shared release workflow (`dan-petty/github-workflows`).
- Enforce the release-file allowlist in `Tests on Main` from the base commit rather than a duplicate scheduled poller.
- Publish container images and release assets before finalizing an immutable release.
- Prevent agents from hand-cutting releases, editing generated version files, or merging release PRs.

## Considered Options

- **Let the shared release workflow arm auto-merge, keep `release_files` in `Tests on Main`, and delete `release-merge.yml`**: chosen.
- **Keep `release-merge.yml` as a scheduled safety net**: rejected, because `release.yml` already arms auto-merge on every push and the poller guards nothing.
- **Maintain a local copy of `release.yml`**: rejected, because shared workflows with external actions belong in `dan-petty/github-workflows`.
- **Publish the GitHub release before building images**: rejected, because immutable releases lock assets and images must tag before publication.
- **Hand-cut `release/*` branches with `towncrier` fragments and `devops release`**: rejected, because custom release paths cause skew and stacked pull requests.

## Decision Outcome

Chosen option: "Let the shared release workflow arm auto-merge, keep `release_files` in `Tests on Main`, and delete `release-merge.yml`", because one automatic path removes duplicate code while GitHub rulesets, `Tests on Main`, and `hold-release` enforce every release control.

- **Tool-derived releases.** [`.github/workflows/release.yml`](../../.github/workflows/release.yml) calls `dan-petty/github-workflows` on pushes to `main` using `RELEASE_APP_PRIVATE_KEY` in the `release` environment (`release-please-action` bundling `release-please` `17.6.0`). `release-please-config.json` keeps `release-type: python`, `bump-minor-pre-major: true`, `always-update: true`, `draft: true`, `force-tag-creation: true`, and `extra-files` (`uv.lock`). No code, test, or doc predicts a future version.
- **Single automatic merge path and hold control.** On each push to `main` that opens or updates a release pull request, `release.yml` enables GitHub auto-merge with the release App token unless `hold-release` is set. To hold a release, a person sets `hold-release` and disables auto-merge once; subsequent pushes keep auto-merge off until the label is removed.
- **File guard and required checks.** `Tests on Main` runs `devops_cli.release.release_files` from the base commit to verify the compare diff modifies only `RELEASE_FILES` (`.release-please-manifest.json`, `CHANGELOG.md`, `pyproject.toml`, `uv.lock`). Workflow contracts forbid skipping required checks `Static Analysis`, `Tests & Coverage`, and `Semantic PR title` on `pull_request` ([ADR 0043](0043-required-checks-and-main-ruleset-gate-merges.md)).
- **Draft-first immutable publish order.** Merging `chore(main): release <version>` creates a draft release and tag. [`.github/workflows/publish.yml`](../../.github/workflows/publish.yml) guards already-published versions, builds, scans, attests, and tags four container images (`devcontainer`, `service`, `runner`, `mcp-server`), and runs `Upload Release Assets` only after every image succeeds to attach wheel, sdist, and `SHA256SUMS.txt` and publish the release.
- **Governance.** Agents change the release workflow only through ordinary pull requests, and never merge releases or edit `CHANGELOG.md`, `.release-please-manifest.json`, or release version lines by hand. Milestones remain planning buckets without version meaning, OpenSpec archives land in closing pull requests ([ADR 0062](0062-openspec-changes-plan-each-item.md)), and Argo CD tracks release tags ([ADR 0060](0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md)).

### Consequences

- Good, because deleting `release-merge.yml` and `merge_candidate.py` removes duplicate release logic and leaves one automatic merge path.
- Good, because `hold-release` is enforced directly by the shared release workflow on every push to `main`.
- Bad, because holding an already-armed release PR requires both adding `hold-release` and clicking **Disable auto-merge** once before checks pass.

### Confirmation

`tests/release/test_release_files.py`, `tests/invariants/test_workflow_contracts.py`, `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/roadmap/test_roadmap_adr.py`, and `tests/roadmap/test_roadmap_alternatives.py`.

## More Information

- [RELEASE_CYCLE.md](../../RELEASE_CYCLE.md), [ADR 0060](0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md), [ADR 0043](0043-required-checks-and-main-ruleset-gate-merges.md).
- Issues `#8548`, `#8343`, `#5233`, `#5249`, `#7220`, `#7980`.

## Status History

2026-12-11: Supersedes ADR 0050 (#8548).
2026-12-20: Fact out of date: section Decision Outcome, `Upload Release Assets` waits for no image job, so a failed image job leaves no draft release (#10831).
2026-12-21: Fact out of date: section Decision Outcome, `Tag the Images and Publish the Release` moves the image tags and then publishes the release, after the image jobs end; a failed image job still leaves no draft release (#10857).
2026-12-24: Fact out of date: sections Decision Drivers and Decision Outcome, the shared release workflow runs release-please 17.13.1, not 17.6.0 (#11425).
