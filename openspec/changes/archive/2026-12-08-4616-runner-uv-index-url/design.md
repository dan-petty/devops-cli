# Design

## Decisions

- Add `python_index_url: HttpUrlStr | None = None` on `RoadmapImplementConfig` so operators can point all runner Jobs to a read-only pull-through index via config or `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL`.
- Pass `UV_INDEX_URL` inside `src/devops_cli/roadmap/phases/agent.py`'s `environment()` next to `UV_CACHE_DIR` so every repository's agent subprocesses receive the exact same environment setting with zero repository branching.

## Rejected alternatives

- GitHub Actions cache scope model: requires new Service code to populate/copy caches between branches and an admission policy change.
- Shared writable PersistentVolume cache across runner Jobs: allows one issue branch Job to poison packages read by another Job.
- Re-embedding a dependency seed layer in the runner image: previously removed (`#8071`, `#8775`) because runner images stay repository-neutral.
