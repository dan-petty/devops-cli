# Proposal: #7372

## Why

`devops k8s image-pins --dry-run` prints no `git fetch` line for a source of another repository. `SourceTrees` records the fetch commands and `collect_image_pins` keeps `planned`, but the command never reads the fetch commands, so a person cannot see which repositories a real run fetches.

## What Changes

- Store `fetches` on `ImagePins` in `src/devops_cli/k8s/image_pins.py` from `trees.planned` so fetch commands stay distinct from render commands that `run_subprocess` already prints.
- Print each planned fetch command in `k8s_image_pins` (`src/devops_cli/commands/k8s/image_pins.py`) through `print_dry_run_command` before `image_pins_dry_run`.
- Add dry-run regression tests in `tests/k8s/test_image_pins.py`.

## Capabilities

- `k8s-image-pins`: The `--dry-run` output prints each planned `git` fetch command of another repository before the resolve-request preview line.

## Impact

- Modified files: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/commands/k8s/image_pins.py`, `tests/k8s/test_image_pins.py`.
- No user breaking changes, no new external dependencies, and no change to `collect_image_pins` side effects.

## Feasibility

Verified in `src/devops_cli/k8s/image_pins.py` and `src/devops_cli/commands/k8s/image_pins.py`: `_fetch` records commands into `SourceTrees.planned` without calling `run_subprocess`, and `k8s_image_pins` returns at `if dry_run:` after `print_info(MESSAGES.k8s.image_pins_dry_run)` without printing `trees.planned`.

## Existing Tool Considered

None. The alternatives check in #7372 (`2026-11-27`) recorded verdict `none`: printing `trees.planned` in the existing command through `print_dry_run_command` takes ~3,000 tokens and ~20 minutes without a new external library.
