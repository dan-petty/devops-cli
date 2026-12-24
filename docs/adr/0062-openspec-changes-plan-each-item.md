---
status: accepted
date: 2026-12-08
decision-makers: [owner]
issue: 5242
tracker: 5233
supersedes: ["0010"]
kind: tool
body-hash: 19d41d3784603583a96bbcc011c45a57aea48f8480881563d8b55c9810004d2b
---

# OpenSpec changes plan each item

## Context and Problem Statement

ADR 0010 (2026-10-23) replaced the task files with OpenSpec. Its body has 9,120 words: a trial, a cutover plan and rules that are no longer true. It says that a plan is the first commit of the pull request of its item, but plan pull requests now merge before their code (#8349). It names `tools.lock` and the `devops ci` rows, which #6555 removed and #8042 removed. The core decision stays, so this record writes again the rules and the rejected options that stay in force.

## Decision Drivers

- Each agent reads one planning format from one place.
- Use open tools and their standard conventions, not project formats (owner, 2026-10-22).
- Only `openspec validate` checks a plan. A custom rule stays only where no standard tool can express it (owner, 2026-12-01).
- A version lives only in the manifest of its package manager, and Renovate updates it (owner, 2026-11-19).
- A tool choice stays replaceable behind a standard interface (owner, 2026-11-13).

## Considered Options

- **OpenSpec changes, archived in the pull request that closes the item**: chosen.
- **Task files, alone or next to the changes**: rejected, because each agent must learn a project format, and two records of one item conflict.
- **Archive at a release cut, in merge order**: rejected, because no release cut exists and the order needs custom code.
- **An archive job after the merge**: rejected, because it needs a push to `main` or a second pull request for each item.
- **A union merge driver for `spec.md`**: rejected, because it hides a lost edit.
- **The `core` profile with the archive and sync skills**: rejected, because those skills write the living specs outside the pull request that closes the change.
- **A forked schema**: rejected, because a fork drifts from each template release of the tool.
- **An install with no version pin, or `npx`**: rejected, because the version floats.
- **A custom plan gate with overlap, length and scaffold rules**: rejected, because the upstream validator is the check of a plan (owner, 2026-12-01).

## Decision Outcome

Chosen option: "OpenSpec changes, archived in the pull request that closes the item", because the living spec changes with the code. Each agent uses the stock OpenSpec commands.

- Each roadmap item is one change, `openspec/changes/<issue>-<slug>/`, in the default `spec-driven` schema. A change holds a proposal, a spec delta or `skip_specs: true`, a design when it is necessary, and the tasks. Each repository that the Service plans for keeps its own `openspec/`.
- A plan comes in one of two paths. A plan pull request merges it first, with one `Plans #<issue>` line and no closing keyword. Or the plan is the first commit of the pull request of the code.
- The pull request that closes the issue runs `openspec archive` in its last commit. Only this command writes `openspec/specs/<capability>/spec.md`. When two pull requests archive into one capability, the author of the second resolves the conflict.
- Only `openspec validate` checks a plan, in the pre-commit hooks `openspec-validate` (`--all --strict`) and `openspec-archived` (`--archived`). The validator also fails an archived change that has an open task.
- `devops pr check-readiness` keeps three rules. A pull request that closes an item adds the archived folder of its change and writes no record of another change: no OpenSpec command expresses these two rules. An implement pull request has no unticked task: `openspec validate --archived` expresses this rule, but the readiness check reads the pull request through the GitHub API, so it also covers a repository whose CI does not run that validator.
- The committed skills are the four skills of the `custom` profile: propose, explore, apply and update. The project commits no archive or sync skill. OpenSpec writes them with telemetry off and with a configuration of the project (`XDG_CONFIG_HOME`), so the profile of a developer does not change them.
- The root `package.json` pins OpenSpec as a devDependency, `package-lock.json` locks it, and the npm manager of Renovate updates it.

### Consequences

- Good, because the living spec agrees with the merged code.
- Good, because the plan check is the upstream validator, with no custom gate to keep.
- Bad, because two pull requests that archive into one capability conflict in `spec.md`.
- Bad, because only review finds a change of behavior in a change that sets `skip_specs`.
- Bad, because the hooks and the pull request that archives need Node and the pinned `openspec`.

### Confirmation

- The pre-commit hooks `openspec-validate` and `openspec-archived`, which `make lint` runs in the `Static Analysis` job of CI.
- `tests/github/test_item_grounding.py`, for the rules `archives_its_change` and `writes_only_its_own_record` of `devops pr check-readiness`.
- `tests/roadmap/test_roadmap_draft_readiness.py`, for the refusal of an unticked task.

## Leaving the Tool

Interface: the stock `openspec` command and the folders `openspec/changes/<issue>-<slug>/` and `openspec/specs/<capability>/spec.md`. `isolated_openspec` in `src/devops_cli/openspec/tool.py` starts the command, and the roadmap reads the folders by path.

Revisit when: OpenSpec has no release for 90 days, changes its license, adds an install script or makes telemetry impossible to switch off by environment. Also revisit when more than half of the changes archived in 30 days have no spec delta, or when `openspec archive` stops its spec merge. The help of OpenSpec 2.3.0 says that this merge is in maintenance mode (Fission-AI/OpenSpec#2033).

Exit cost: on 2026-12-04, a replacement moves 451 living specs and the active changes to its format, and the 2,227 archived changes stay as history. It changes `src/devops_cli/openspec/`, 25 other modules of `src/` that import the OpenSpec package or constants, the OpenSpec constants of `config/constants.py` and `config/defaults.py`, the two hooks, the four skills and `openspec/config.yaml`.

## More Information

- `openspec/config.yaml`, `docs/SDLC.md` and `CONTRIBUTING.md` hold the operations text.
- [ADR 0010](0010-openspec-is-the-spec-and-change-proposal-layer.md): the evaluation, the trial and the first cutover.
- #5242 (this record), #6409 (the npm pin), #8042 (`devops ci` and `devops openspec check` left).

## Status History

- 2026-12-08: Supersedes ADR 0010 (#5242).
- 2026-12-24: Fact out of date: OpenSpec is the one entry of `dependencies` in the root `package.json`, not a devDependency (#11423).
