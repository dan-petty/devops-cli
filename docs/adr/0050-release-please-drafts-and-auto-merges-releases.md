---
status: superseded
superseded-by: ["0067"]
date: 2026-12-04
decision-makers: [owner]
issue: 5249
tracker: 5233
supersedes: ["0013"]
body-hash: 9a8783d8fa7efb032021816257d67840b3918094176e006eafc61337cbe844da
---

# Release-please drafts releases and release-merge arms auto-merge

## Context and Problem Statement

[ADR 0013](0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md) dropped custom release branches and cuts in favor of `release-please`, but its prose conflicted with draft releases, `publish.yml`, and live scheduled merges. Checking required CI statuses inside `merge_candidate` also caused spurious failures whenever checks were still running. On 2026-11-12, owner decision 1 chose Option A with immutable releases enabled.

## Decision Drivers

- Keep version derivation, changelog generation, and release PR updates in `release-please` (`17.6.0`).
- Let GitHub branch rulesets and required checks gate merges rather than polling checks twice.
- Publish container images and release assets before finalizing an immutable release.
- Prevent agents from hand-cutting releases, editing generated version files, or merging release PRs.

## Considered Options

- **Arm `gh pr merge --auto` after static guards, draft releases first, and publish after images**: chosen.
- **Require green check runs and clean mergeability inside `merge_candidate`**: rejected, because duplicate check guards fail while required checks are still in progress.
- **Publish the GitHub release before building images (`softprops/action-gh-release`)**: rejected, because immutable releases lock assets and images must tag before publication.
- **Hand-cut `release/*` branches with `towncrier` fragments and `devops release`**: rejected, because custom release paths cause skew and stacked pull requests.
- **Evaluate `hold-release` inside the push-triggered release job**: deferred until an upstream template release wires the check.

## Decision Outcome

Chosen option: "Arm `gh pr merge --auto` after static guards, draft releases first, and publish after images", because GitHub's ruleset enforces required checks once static guards pass and immutable releases publish only verified artifacts.

- **Tool-derived releases.** [`.github/workflows/release.yml`](../../.github/workflows/release.yml) calls `dan-petty/github-workflows` on pushes to `main` using `RELEASE_APP_PRIVATE_KEY` in the `release` environment (`release-please-action` bundling `release-please` `17.6.0`). `release-please-config.json` keeps `release-type: python`, `bump-minor-pre-major: true`, `always-update: true`, `draft: true`, `force-tag-creation: true`, and `extra-files` (`uv.lock`). Repository squash defaults stay `COMMIT_OR_PR_TITLE` and `COMMIT_MESSAGES`. No code, test, or doc predicts a future version.
- **Draft-first immutable publish order.** Merging `chore(main): release <version>` creates a draft release and tag. [`.github/workflows/publish.yml`](../../.github/workflows/publish.yml) guards already-published versions, builds, scans, attests, and tags five container images (`devcontainer`, `service`, `runner`, `mcp-server`, `uv-seed`), and runs `Upload Release Assets` only after every image succeeds to attach wheel, sdist, and `SHA256SUMS.txt` and publish the release.
- **Auto-merge safety net and static guards.** Urgent fixes (`release-now`, `priority/p0-critical`, or `scope/security` with `priority/p1-high`) and pushes via the release App enable auto-merge. Every 6 hours, [`.github/workflows/release-merge.yml`](../../.github/workflows/release-merge.yml) runs `devops_cli.release.merge_candidate` on static guards alone (open non-draft PR, release App author, `release-please--branches--main` in-repo branch, `autorelease: pending` without `hold-release`, valid semver title, and compare diff restricted to `RELEASE_FILES`), then runs `gh pr merge --auto --squash --match-head-commit`. `Tests on Main` runs `devops_cli.release.release_files` from the base commit, and workflow contracts forbid skipping required checks `Static Analysis`, `Tests & Coverage`, and `Semantic PR title` on `pull_request`.
- **Governance and restated rules.** Agents change the release workflow only through ordinary pull requests, and never merge releases or edit `CHANGELOG.md`, `.release-please-manifest.json`, or release version lines by hand. Milestones remain planning buckets without version meaning, OpenSpec archives land in closing pull requests ([ADR 0010](0010-openspec-is-the-spec-and-change-proposal-layer.md)), and Argo CD tracks `main` until the grouped Renovate tag cutover ([ADR 0040](0040-renovate-pins-product-refs-to-release-tags.md)).

### Consequences

- Good, because running checks never cause false failures in `release-merge.yml` and immutable releases always contain verified images and assets.
- Good, because one concise decision record consolidates all active release rules within the ADR token budget.
- Bad, because disabling a release after static guards requires adding `hold-release` or disabling auto-merge before required checks complete.

### Revisit Condition

Revisit when upgrading the reusable workflow beyond `release-please` `17.6.0` or changing draft/immutable release settings.

### Confirmation

`tests/release/test_release_merge_guards.py`, `tests/release/test_release_merge_pick.py`, `tests/release/test_release_files.py`, `tests/invariants/test_workflow_contracts.py`, `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/roadmap/test_roadmap_adr.py`, and `tests/roadmap/test_roadmap_alternatives.py`.

## More Information

- [RELEASE_CYCLE.md](../../RELEASE_CYCLE.md), [ADR 0040](0040-renovate-pins-product-refs-to-release-tags.md), [ADR 0043](0043-required-checks-and-main-ruleset-gate-merges.md).
- Issues `#5249`, `#5233`, `#5388`, `#7328`, `#7444`, `#7933`, `#7980`.

## Status History

- 2026-12-04: Supersedes [ADR 0013](0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md) (#5249).
- 2026-12-04: Fact out of date: the shared release workflow arms auto-merge on each release pull request, squash commits use `PR_TITLE` and `PR_BODY`, and Application `devops` follows release tags (#6851, #2266, dan-petty/homelab#505).
- 2026-12-06: Fact out of date: the release workflow builds four container images with no seed image (#8451).
- 2026-12-11: Superseded by ADR 0067.
