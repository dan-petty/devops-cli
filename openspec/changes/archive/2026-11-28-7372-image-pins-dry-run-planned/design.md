# Design

## Decisions

- Add `fetches: tuple[tuple[str, ...], ...] = ()` to `ImagePins` and populate `fetches=trees.planned` in `collect_image_pins`. Keep `planned` unchanged (`(*trees.planned, *pins.planned)`) so existing tests stay compatible.
- In `k8s_image_pins`, when `dry_run` is true, iterate `pins.fetches` and pass each command as a `list[str]` to `print_dry_run_command` before `print_info(MESSAGES.k8s.image_pins_dry_run)`. This reuses the `Would run command: <command>` format of `run_subprocess` and avoids duplicating `helm template` or `kubectl kustomize` lines that `run_subprocess` already prints during rendering.

## Rejected alternatives

- Print `pins.planned` directly inside `k8s_image_pins`: `pins.planned` also includes `helm template` and `kubectl kustomize` commands that `run_subprocess` already prints in `_render_chart` and `build_manifest_path`, so iterating `pins.planned` would print render commands twice.
- Print inside `_fetch` or `collect_image_pins`: `deploy-stack` prints `trees.planned` itself, and `research/render.py` calls `collect_image_pins` as a library function.
