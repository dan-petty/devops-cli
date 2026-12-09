# Proposal: #9231

## Why
The runner image builds with `UV_PYTHON_DOWNLOADS=never`, so uv can use only the Python of the devtools image. `.python-version` held the patch `3.15.2`. The devtools image 1.11.5 holds Python 3.15.3, so `uv sync --locked --group dev` in the smoke step of the runner image stopped with "No interpreter found for Python 3.15.2". Each patch update of the devtools image would break the build again, and the checkout of each Job.

## What Changes
`.python-version` holds the minor `3.15`. It matches `requires-python = ">=3.15"` and the `python-version: "3.15"` of the CI workflows. The requirement "uv picks the interpreter of each checkout" says that `.python-version` names a minor, with a scenario for it. No product code changes.

## Capabilities
Modifies `roadmap-implement-runner`: the requirement "uv picks the interpreter of each checkout" and adds the scenario "A patch update of the devtools image".

## Impact
A patch update of the Python in the devtools image no longer breaks the runner image or the checkout of a Job. The local `uv sync` uses any installed Python 3.15. The exact patch comes from the devtools image and `uv.lock` holds no Python patch.

## Feasibility
With `UV_PYTHON_DOWNLOADS=never`, `uv sync` with `.python-version` set to `3.15.99` fails with "No interpreter found". With `3.15` it passes on the host Python 3.15.3. The Runner Image check runs the smoke step with the new pin.

## Existing Tool Considered
uv. It accepts a minor in `.python-version`. No new code.
