# Proposal: #9517

## Why

A pull request that names an issue with the footer line `Refs #<n>` closes that issue at the next release (#9517). release-please writes such a line as `closes [#<n>](...)` in the body of the release pull request, and GitHub closes issue `<n>` when that pull request merges. On 2026-12-12 the P0 item #8889 was closed as completed this way: the squash commit 10efab8b8 of #9499 ends with the line `Refs #8889`, `CHANGELOG.md:60` holds `closes [#8889](...)` for it, and the issue records that the release delivered none of the work of #8889. `CONTRIBUTING.md:228` tells each author to write exactly that line, so the defect repeats at each release.

## What Changes

- `src/devops_cli/roadmap/pull_form.py` gains `refs_footer_problems(body)`: one problem for each line of the final paragraph of a body whose text, with the whitespace at its ends removed, starts with `Refs #<n>`. A `Refs #` line in an earlier paragraph gives no problem, and neither does a final paragraph that holds no such line.
- `devops pr check-readiness` adds one `BlockerKind.GROUNDING` blocker for each such line, for a plan pull request and for a delivery, and exits 1. `devops pr ready` prints the blocker as a warning and `devops pr monitor` exits 2 with it, through the verdict they already read.
- `MESSAGES.pr.form_refs_footer` gives the text of the problem. It names the footer line, the closing reference that release-please writes from it, and the fix.
- `CONTRIBUTING.md` tells an author to name an issue that the pull request does not deliver in a sentence of the body, and never in a `Refs #` footer line of the final paragraph. It also says that `devops pr check-readiness` refuses such a line.
- The docstring of `devops pr check-readiness` names the new rule, and `docs/CLI_REFERENCE.md` is regenerated from it.
- `devops pr create` keeps its behavior: it checks no title and no body of a delivery, and it checks the plan form as it does now. `build_body`, `build_plan_body` and `plan_body_problems` keep their behavior, so a `Refs #` line in the `why` text of a delivery, which sits above the final paragraph, stays allowed.
- The change deletes no code. A new blocker of a command, a new message and a new rule of the guide are behavior that a consumer observes, so the change carries a spec delta.

## Capabilities

### New Capabilities

None. The rule extends the body rules that `pull-request-form` owns, the readiness gate that `pr-merge-readiness` owns, and the guidance that `pr-lifecycle-docs` owns.

### Modified Capabilities

- `pull-request-form`: a new requirement holds the rule of `refs_footer_problems` and its safe forms.
- `pr-merge-readiness`: a new requirement holds the readiness blocker, and the requirement "Readiness judges no form of a delivery body" is narrowed to allow this one rule of a delivery body.
- `pr-lifecycle-docs`: a new requirement holds the rule that `CONTRIBUTING.md` states for a reference to an issue.

## Impact

- `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/commands/pr.py`.
- `tests/roadmap/test_roadmap_pull_form.py`, `tests/github/test_merge_readiness.py`, `tests/commands/test_pr.py`.
- `CONTRIBUTING.md`, and `docs/CLI_REFERENCE.md` from `uv run devops docs generate`.
- No dependency, no manifest, no workflow and no service change. The change fits one pull request.

## Feasibility

Confirmed in this checkout on 2026-12-12, with no request to GitHub:

- `git show -s --format=%B 10efab8b8` ends with the line `Refs #8889`, and `CHANGELOG.md:60` holds `closes [#8889](https://github.com/dan-petty/devops-cli/issues/8889)` for that commit. release-please read the footer line of the final paragraph as a closing reference.
- `git show -s --format=%B d004ff9` holds `Refs #8884, #9380` in a paragraph above the last one, and `CHANGELOG.md:269` holds only `closes [#9392](...)`. A `Refs #` line outside the final paragraph gives no reference, so a rule over the final paragraph alone refuses no safe text.
- `git show -s --format=%B bf5faac` ends with the paragraph `Refs #9360` then `Closes #9395`, and `CHANGELOG.md:281` holds `closes [#9360] [#9395]`. A `Refs #` line gives a reference also when `Closes` follows it in the same paragraph, so the rule reads each line of the final paragraph and not only its first line.
- `CHANGELOG.md:405` holds `closes [#9270] [#9286] [#8889] [#9311]` for 3c567d7, whose final paragraph is `Closes #9270` and three `Refs #` lines. The issue body records that #8889 stayed open at that release, so GitHub closed only the first number of that list. One sentence of the issue says that the release notes show no reference when `Closes` comes first, and this line contradicts it; the rule of the final paragraph refuses each `Refs #` line, so it covers this case as well.
- A probe of the commits of `origin/main` (4,218 commits, each body split at its blank lines) finds 8 whose final paragraph holds a `Refs #` line, and 6 of them hold a `closes` reference in `CHANGELOG.md`: :60, :281, :405, :408, :1736 and :1757. The other 2, e5dee92 and a274b9e, hold no `closes` reference there. One of the 6 closed an issue that its pull request did not deliver (#8889).
- `release-please-config.json` holds `release-type`, `include-v-in-tag`, `include-component-in-tag`, `bump-minor-pre-major`, `always-update`, `draft`, `force-tag-creation`, `changelog-sections` and `packages`, and no key for the rendering of a reference. So no setting of the release tool keeps the reference out.
- `CONTRIBUTING.md:228` holds the guidance "Name any other issue with no such keyword, for example `Refs #<n>`". `git grep -n "Refs #"` finds that line only, outside `CHANGELOG.md` and `openspec/changes/archive/`, so one document changes.
- The GraphQL `ClosedEvent` of #8889, the closer #9506 and the reopen of the item are the evidence of the issue body, which this plan does not read again.

## Existing Tool Considered

The alternatives check of the issue body records the verdict `none` with no tool, and the searches of that block name only release-please itself (Apache-2.0, last activity 2026-12-04). release-please writes the `closes` link and its configuration has no option to keep it out, as the key list above shows, so it is the writer of the reference and no guard against it. The block also records that no tool refuses a `Refs #` footer in a pull request body.

The change builds the guard instead, and this is its written cost: about 15,000 tokens and about half a day to build, keep and fix, for one pure function, one message, one call in the readiness gate, three test cases and one sentence of the guide. No internal code is deleted.
