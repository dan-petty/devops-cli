# Design: Remove parent-resolved duplicate dependencies

## Decisions
1. **Parent ownership**: Remove direct `==` pins only for packages that are guaranteed transitive dependencies of a remaining direct runtime dependency in `pyproject.toml` (`pydantic`, `httpx2`, `boto3`, `logfire[httpx]`, `pydantic-ai[spec]`, `keyring`, `kubernetes`, `textual`, `requests`, `uvicorn`).
2. **Explicit `logfire[httpx]` extra**: Changing `"logfire==6.2.0"` to `"logfire[httpx]==6.2.0"` ensures `opentelemetry-instrumentation-httpx` remains a direct extra requirement of `logfire` without duplicating its pin.
3. **`deptry` `DEP003` allowlist**: Document each directly-imported parent-owned module in `[tool.deptry.per_rule_ignores].DEP003` with its owning parent package so `deptry src` continues to catch unintended transitive imports.
