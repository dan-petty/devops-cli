# Proposal: #7971

## Why

`openspec/specs/release-images/spec.md` names three release images where the release builds four. The requirement "One build per image" names `service`, `runner` and `mcp-server`. The matrix of the job `image` of `.github/workflows/publish.yml` names those three and `uv-seed`, and the requirement "Release publishes and verifies the uv-seed image" of `openspec/specs/container-image-layers/spec.md` states it. A reader of `release-images` learns of a release of three images, and no check compares the spec with the matrix.

## What Changes

- The requirement "One build per image" of `release-images` names `service`, `runner`, `mcp-server` and `uv-seed`, and keeps the one-build rule, the digest push and the revision label for each of the four.
- `devops openspec check` gains a check that reads the matrix of the job `image` and the statement of the requirement, and reports each image of the matrix that the statement does not name.
- The requirement "Each image promotes on its own" keeps its text: it already names the four images.
- The Purpose of `release-images` keeps its sentence. `CONTEXT.md` gives the writing of a living spec to `openspec archive`, the project records no rule for a Purpose change, and #8025 holds that decision.
- The change carries two spec deltas, because the text of the requirement and the finding of the gate are what a consumer observes.

## Capabilities

`release-images`, `openspec-check`.

## Impact

- A reader of `openspec/specs/release-images/spec.md` finds the four images of the release matrix in the build requirement.
- The `openspec` check of `devops ci` fails when the requirement names fewer images than the matrix, so the two cannot drift apart again.
- No image, tag, release or workflow changes: `uv-seed` is already in the matrix, is published, verified and scanned, and its build already carries the revision label.
- The Purpose of the capability names three images: the project records no rule for a Purpose change, and #8025 holds that decision.
- One pull request holds the change.

## Feasibility

- The premise holds. The probe lines of this run name each file that the issue cites: "The path `openspec/specs/release-images/spec.md` is a file of the staging commit.", "The path `.github/workflows/publish.yml` is a file of the staging commit.", "The path `.github/workflows/release-image.yml` is a file of the staging commit.", "The path `openspec/specs/container-image-layers/spec.md` is a file of the staging commit." and "The path `release.yml` is no file at the root of the staging commit. These files of the commit are candidates: `.github/workflows/release.yml`. No commit in the history deleted or renamed it."
- `git grep -n "          - image: " -- .github/workflows/publish.yml` prints four lines, at lines 276, 285, 291 and 299, and `git grep -c` prints `.github/workflows/publish.yml:4`.
- `git grep -n "One build per image" -- openspec/specs/release-images/spec.md` prints `openspec/specs/release-images/spec.md:8:### Requirement: One build per image`, and the statement of that requirement names `service`, `runner` and `mcp-server` with no `uv-seed`.
- `git grep -n "uv-seed" -- openspec/specs/release-images/spec.md` prints no line, and `git grep -n "uv-seed" -- openspec/specs/container-image-layers/spec.md` prints the requirement "Release publishes and verifies the uv-seed image".
- The issue names `.github/workflows/release.yml` for the matrix. That file is the render of the library template and calls `publish.yml`, which holds the matrix in its job `image`; the requirement "Each image promotes on its own" cites `publish.yml` already.
- A plan of this repository cannot change the text of a living spec on its own. `devops roadmap plan-recheck` refuses a spec delta whose every task group changes only documents: "skip_specs is false, and every path in `changes` is under tests/, .github/workflows/, docs/, openspec/ or src/devops_cli/ai/knowledge_base/. These paths need no spec delta." It refuses a group that writes the living spec: "`openspec/specs/release-images/spec.md` is under openspec/specs/, and only openspec archive writes living specs." So the change that a consumer observes is the check of the gate, and the delta carries the text.
- The first checks of the implementation against the real system, each with its command: `uv run devops ci test tests/openspec/test_openspec_gate.py`, `uv run devops openspec check`, `uv run devops ci --check --only openspec,docs`, and after the archive `git grep -n -A3 '^### Requirement: One build per image' -- openspec/specs/release-images/spec.md`, which names the four images.

## Existing Tool Considered

OpenSpec, the open and maintained spec and change tool that ADR 0010 makes the layer of this project, covers the need: it writes the living spec from the delta of a change, and `openspec archive` moves the change folder. The change builds no tool of its own: the check is one finding of `devops openspec check`, which already runs OpenSpec and reports what it finds. The check costs about 40 lines of code and one test module, about 20k tokens to build, keep and fix, and about two hours of work. The change deletes no code. The alternatives check of the issue body gives the verdict `not-applicable` for this item: class docs, no model call, and it names no tool.
