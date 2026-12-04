---
status: superseded
date: 2026-10-23
decision-makers: [owner]
issue: 1861
supersedes: ["0012"]
superseded-by: ["0050"]
amended-by: ["0040"]
body-hash: 925b8bc4bfb68188c23ad6382749a15c83793ac24e662e45e8bd2975cb8dd1d5
---

# Releases use release-please as it ships, and agents stay out of them

ADR 0012 adopted release-please, but it put a custom design around the tool. That design had a draft release, a publish order through `softprops/action-gh-release`, a tag ruleset as the production gate and Argo CD on semver tags. It also had a cutover of thirteen steps, a rehearsal of ten premises, a `Release-As` path and estimates of future versions. It kept the roadmap planner and gave it date-titled buckets. Agents misread the bespoke release path again and again: wrong pull request titles and bases, stacked pull requests and a republished version.

On 2026-10-23 the owner decided to keep agents as far from the release workflow as possible, because open tools already do it well. The owner also said: "Do not attempt to anticipate the release workflow versioning or make that part of the new workflow." Every instruction that conflicts with this decision is deleted.

## Decision

- **The tool makes every release.** `.github/workflows/release.yml` runs `googleapis/release-please-action` on each push to `main`, in manifest mode with the `python` release type. It opens or updates one release pull request. A person merges that pull request, or the scheduled merge does. The run of that merge creates the GitHub release and its tag.
- **An urgent fix merges the release pull request** (amended on 2026-10-29 for [#1966](https://github.com/dan-petty/devops-cli/issues/1966), as the owner asked on 2026-10-23: "implement this functionality as recommended using logical labeling and rules"; amended on 2026-10-30 for [#2768](https://github.com/dan-petty/devops-cli/issues/2768), because intake gives a security fix `scope/security` and no longer `type/security`). When the pull request of the pushed commit has the label `release-now`, or closes an issue labeled `priority/p0-critical`, or `scope/security` with `priority/p1-high`, the release workflow turns on GitHub auto-merge of the release pull request with the App token. GitHub merges it when its required checks pass. An agent never merges it, and never sets `release-now`.
- **The release pull request merges every 6 hours** (amended on 2026-11-07 for [#3921](https://github.com/dan-petty/devops-cli/issues/3921), as the owner asked on 2026-11-07: "I also want to enable automerge release please pull requests every 6 hours"). The workflow `release-merge.yml` merges it with the release App token when the guards of [RELEASE_CYCLE.md](../../RELEASE_CYCLE.md) hold, and not while the label `hold-release` is set. An agent never merges it by hand.
- **The same run publishes.** When the action reports a new release, later jobs upload the wheel, the sdist and `SHA256SUMS.txt` to that release. Other jobs build, smoke-test, attest and tag the two images with the release tag and `latest`. There is no draft release and no extra publish order.
- **A GitHub App token runs the action.** A pull request that `GITHUB_TOKEN` opens starts no workflow, so the release pull request needs the App token to run its checks. The token has contents, issues and pull requests write. The `release` environment holds the App client ID and private key.
- **The version comes from the tool.** `release-please-config.json` sets `bump-minor-pre-major` and sets nothing else that steers a version. No code, test, document or setting in this repository predicts, computes or checks a future version.
- **The pull request title is the changelog line.** Each title is a Conventional Commit, and the `Semantic PR title` check enforces it. The squash commit takes the title.
- **Release files** (amended on 2026-10-23, when the owner lifted the agent restriction on the release files). release-please writes `CHANGELOG.md`, `.release-please-manifest.json` and the version lines, so nobody edits them by hand. Agents change the release workflow and its configuration through ordinary pull requests, as any other change.
- **Argo CD keeps tracking `main`.** The applications do not follow tags, and the tag flip of [#1862](https://github.com/dan-petty/devops-cli/issues/1862) is not done.
- **The roadmap planner is deleted.** `devops roadmap reprioritize`, `close`, `render` and `migrate`, the document writer and `docs/ROADMAP.md` are deleted. Intake puts each new item in the backlog. A milestone is a planning bucket that a person sets, and no code reads its title as a version.
- **The bespoke release path is deleted.** Release branches, the cut, changelog fragments, `Part of #N`, the release notes tooling and `devops release` are gone. Each topic pull request targets `main` and closes one issue.
- **The OpenSpec archive stays where ADR 0010 puts it**: in the pull request that closes the issue.

## Consequences

- A person releases by merging the release pull request, and GitHub merges it for an urgent fix. There is no schedule. [`RELEASE_CYCLE.md`](../../RELEASE_CYCLE.md) is the procedure.
- A person keeps the repository settings that the tool needs: the App, the `release` environment, the squash title and body, and the required checks ([#1864](https://github.com/dan-petty/devops-cli/issues/1864)).
- The changelog holds titles only. The long entries of the old fragments are not kept.
- Because Argo CD tracks `main`, a tag deploys nothing. A tag ruleset is optional.
- The first release that release-please makes is examined after it exists ([#1865](https://github.com/dan-petty/devops-cli/issues/1865)). Nobody predicts its version.

## Status History

ADR 0013 supersedes [ADR 0012](0012-releases-are-derived-by-release-please-from-trunk-and-milestones-are-planning-buckets.md).
2026-11-25: Amended by ADR 0040, section Decision Outcome.
2026-11-26: Fact out of date: section Decision, a release is a draft until `Upload Release Assets` attaches its files and publishes it (#7328).
2026-12-01: Fact out of date: section Decision, `release.yml` calls the release workflow of `github-workflows`, and for a release it calls `publish.yml`, whose jobs publish (#7980).
2026-12-03: Fact out of date: section Decision, an agent sets the milestones too (AGENTS.md, #8243).
2026-12-04: Superseded by ADR 0050.
