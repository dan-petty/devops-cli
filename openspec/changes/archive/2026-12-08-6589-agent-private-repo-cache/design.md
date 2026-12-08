# Design

## Decisions
- Test `valkey.username: "agent"` on private repositories using the existing `FakeServer`, `GitHubApiFake`, `FakeCollector`, `DEVOPS_CLI_VALKEY_USER`, and `config` test seams.
- Keep `for_user` in `src/devops_cli/roadmap/stores/visibility.py` and the `project-brain/shared-cache` living spec unchanged (`skip_specs: true`).

## Rejected alternatives
- Adding a private-repository rule for `brain` or the fact cache: rejected because `brain` only reads public fact data and the living spec reserves private repository caching for `sweep`.
