# Design: Take OpenSpec and Style Dictionary from the devtools image (#8137)

## Context

`openspec` and `style-dictionary` are Node scripts that depend on `node` and the image's `node_modules` tree, so `.github/actions/devtools-commands` cannot copy them as single-file binaries. `Static Analysis` must stay on the runner host because `make test-bwrap` requires host user namespaces.

## Decisions

- **Dedicated `OpenSpec` container job**: Run `openspec validate --all --strict`, `openspec validate --archived`, and `make test-openspec` inside `ghcr.io/dan-petty/devtools` (pinned to the exact tag and digest in `.devcontainer/Dockerfile:10`) with `timeout-minutes: 6` and no `if` condition so it runs on every pull request (including `release-please--*`) and push to `main`.
- **Skip OpenSpec hooks in `Static Analysis`**: Pass `SKIP=openspec-validate,openspec-archived` to `make lint` in `Static Analysis` while keeping the hooks active for local `make lint` and pre-commit runs using `openspec` on `PATH`.
- **Containerized `Design Tokens` job**: Run `.github/workflows/design-tokens.yml` inside the same pinned devtools image and change `Makefile`'s `STYLE_DICTIONARY` default to `style-dictionary` so it resolves from `PATH`.
- **Required check rollout**: Register `OpenSpec` in `_required_check_skip_problems`, the `release-scheduled-merge` spec, ADR 0043 Status History, and SDLC/contributor docs in this pull request; add `OpenSpec` to `dan-petty/infra` `repositories.yaml` only after this PR merges so the job runs on `main` first.
