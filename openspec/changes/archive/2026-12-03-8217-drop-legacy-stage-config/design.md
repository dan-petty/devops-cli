# Design

## Decisions

- Remove the keys in a pull request of their own, with the type `fix(k8s)`. A `fix` opens a release pull request, so the release rolls the ConfigMaps before #8039 merges. A hidden type rolls nothing.
- Remove a key of `roadmap.stage` only when no phase of the Job reads it. `step_tokens` and `plan_defect_limit` stay because `stage_job_phases.py` reads them.
- Keep `roadmap.implement.max_requests` and `max_tool_calls`: the implement job reads them.
- Add no test. The test `test_each_committed_config_map_loads_into_settings` loads both files, and no test asserts a value of a config file (`docs/TESTING.md`).

## Rejected alternatives

- Edit the live ConfigMap with `kubectl`. Argo CD self-heal reverts the edit, and `docs/CLUSTER.md` says that a change goes through git.
- Delete the settings and the keys in one pull request. An image that stops declaring `ai.tasks.stage_review` refuses a live ConfigMap that still holds it (the crash loop after #8071), so the Service would not start until the ConfigMap rolls.
