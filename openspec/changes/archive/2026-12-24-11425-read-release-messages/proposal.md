# Proposal

## Why

The changelog misses 13 released changes since 2026-12-09, 11 of them `feat` or `fix` (#11425). The Release run uses release-please of dan-petty/github-workflows v0.19.1. Its parser refuses these 13 squash messages, so it leaves the changes out.

#8724 added a check for this problem. The check reads the body of the pull request before GitHub wraps its lines. After the wrap, a call such as `count(json.marshal(input))` can start a line, and the old parser stops at its second bracket. So the check passed all 13.

release-please 17.13.1 no longer refuses such a message. dan-petty/github-workflows has it since v0.22.8. This repository did not get the update, because its Renovate queue is full.

## What Changes

- The repository template goes from v0.19.1 to v0.25.0. The jobs for the release, the advisories, the labels and the private-data guard then come from that version.
- `.github/scripts/check-squash-message.mjs`, its test and its two steps in `pr-checks.yml` go, and `package.json` drops `@conventional-commits/parser`.
- `CONTRIBUTING.md`, `docs/SDLC.md` and one test no longer name the check or its parser. ADR 0067 gets a dated line with the new version of release-please.
- The requirement about the command `release_title` moves to `pr-title-labels`, which holds the rule that the command checks. The capability `pr-squash-message-check` goes.

## Capabilities

- Modified: `pr-title-labels` (takes the requirement about the command `release_title`).
- Removed: `pr-squash-message-check`.

## Impact

- The next release run reads each message with release-please 17.13.1. The 13 lost lines do not come back by themselves.
- The new version writes `refs [#N]` where the old one wrote `closes [#N]`. So the merge of a release pull request no longer closes an issue that a merged body only names, the fault of #9517. `devops pr check-readiness` still refuses a `Refs #` line at the end of a body, and its texts still give the old reason.
- release-please 17.13.1 still loses a title with a bracket inside its scope, such as `fix(k8s(prod)): keep the pod`. `cz check` accepts such a title, and only the removed check refused it. No message of `main` since 2026-12-06 has one.
- A message that a later release-please cannot read is found only after the merge. The other repositories work this way already.
- `npm ci` stays in the job `Semantic PR title`, because the check of the UI bundle needs it. #9839 then needs only commitizen of the devtools image, not the parser.
- The change fits one pull request. The change that removes Style Dictionary from `package.json` edits the same lock file, so the second of the two to merge needs a rebase.

## Feasibility

**Premise verdict:** holds

- `CHANGELOG.md` of `main` holds none of #9271, #9285, #9287, #9300, #9334, #9354, #9865, #9902, #9958, #10159, #10927, #11168 and #11178.
- `@conventional-commits/parser` 0.4.1 refuses the 13 messages as `git log` shows them. release-please 17.13.1 reads all 13, and it refuses none of the 1,510 messages of `main` from 2026-12-07 to v0.423.5.
- `copier update --vcs-ref v0.25.0` with Copier 9.19.2 changes four files and leaves no conflict.
- Both versions of release-please, run on this repository at #11178 with no write to GitHub, give the same title, branch, label and changed files for the release pull request. The changelog of 17.13.1 also has the line of #11178.
- The called workflows need no new permission, secret or required input. The guard for private data gets the new input `container`, and without the variable `RUNNER` it is `true`, the default.
- Not checked: a real Release run with the new version. dan-petty/infra and dan-petty/github-workflows make their releases with it.

## Existing Tool Considered

release-please does the work itself, so the change deletes 97 lines of code and tests and one npm package.
