# Proposal: #9966

## Why

A project review ran a program that the reviewed repository commits (#9966). `_shown` in `src/devops_cli/roadmap/project_review/openspec_read.py` called `isolated_openspec(checkout)` with the clone of the reviewed repository. `isolated_openspec` then ran `<clone>/node_modules/.bin/openspec` when the clone held that file.

The program ran with an isolated environment. But a process of the same user can read `/proc/<pid>/environ` of its parent and of the parent of that parent. The `project-review` pod holds the GitHub App key, the model key and the store keys in the environment of `devops roadmap review due`, and with #9956 also in the review child. A reviewer of #9960 showed that a planted program read a key from the environment of its parent.

## What Changes

- `_shown` calls `isolated_openspec()` with no root. The review then runs the `openspec` on PATH, which the image pins, as the stage and implement steps do.
- `_shown` takes no `checkout` parameter, because it no longer uses it.
- A new requirement "The OpenSpec reader runs the pinned openspec" requires that the reader runs no `openspec` that the checkout holds.

## Capabilities

- Modified: `roadmap-project-review`.

## Impact

- A review of any repository runs the OpenSpec version of the devops-cli image, not the version that the reviewed repository pins. `openspec show --json --deltas-only` reads the files of the change, so a small version gap changes no count.
- The Service image installs OpenSpec (root `Dockerfile`), so the step needs no new tool.
- #9960 (#9956) can merge after this change: the review then reaches this step with the credentials of the pod.
- The change fits one pull request: one call, one test and one spec delta.

## Feasibility

- The new test plants an executable `node_modules/.bin/openspec` in the fixture checkout. On main, the OpenSpec fake recorded that program for each call. With the change, it records only `openspec`.
- `uv run pytest tests/roadmap/project_review/ tests/openspec/`: 285 passed.

## Existing Tool Considered

The pinned OpenSpec of the image and `isolated_openspec` of devops-cli. No tool to add, and the change deletes no internal code.
