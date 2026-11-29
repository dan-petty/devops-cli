# Design: #7532

## Decisions
- Add `volume_move_copy_timeout_seconds: Annotated[float, Variable()] = Field(default=DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS, gt=0, ...)` on `KubernetesConfig` so defaults remain 3600 s and non-positive values fail validation cleanly.
- Read `load_settings().k8s.volume_move_copy_timeout_seconds` inside `_MoveRun.copy` in `src/devops_cli/k8s/volume_move.py` when invoking `_run_pv_migrate`.
- Mention `k8s.volume_move_copy_timeout_seconds` in `HELP.k8s.volume_move` so `devops k8s volume move --help` surfaces the setting.
