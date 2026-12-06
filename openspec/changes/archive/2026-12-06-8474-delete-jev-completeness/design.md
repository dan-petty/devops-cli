## Design Decisions

- Delete only completeness-only code, constants, telemetry, settings, commands, and fixtures while keeping unrelated Jev constants such as `CONST_ROADMAP_JEV_EVAL_MAX_CALLS`.
- Keep ADR records unchanged (`docs/adr/0020` historical mention only), and rely on `RoadmapStageConfig`'s `extra="ignore"` so any remaining `stage.jev_completeness` config key loads safely.
