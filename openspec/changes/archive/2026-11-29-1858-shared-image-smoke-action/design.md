# Design

## Decisions
- **Composite action `.github/actions/image-smoke/action.yml`**: Encapsulates both the `smoke.Dockerfile` stage check (`--target "${TARGET}-smoke"`) and the `docker run` / image-size checks (`case "$TARGET"` over `service`, `runner`, `mcp-server`, `uv-seed`). All action inputs reach `run:` via `env:` so no `${{ }}` expression appears inside shell scripts.
- **Keep CI bake + background Trivy scans**: `ci.yml` keeps the single bake build in `mcp-server-image` and interleaves background `.github/actions/image-scan` steps between the `image-smoke` invocations (`mcp-server`, `runner`, `uv-seed`) so image scans continue overlapping smoke runs. When `runner-image-ref` is provided for `uv-seed`, `image-smoke` also runs the offline `uv-seed` + `runner` container check.
- **Single caller path in `release-image.yml`**: `verify` invokes `./.github/actions/image-smoke` once with `target: ${{ inputs.image }}` and `image-ref: ghcr.io/${{ github.repository }}/${{ inputs.image }}@${{ needs.build.outputs.digest }}`.

## Rejected alternatives
- **Reusable workflow (`workflow_call`)**: Caller workflows restrict granted token permissions; a composite action runs directly inside each job's context (as `.github/actions/image-scan` and `.github/actions/devcontainer-smoke` do).
- **Splitting `ci.yml` into `image.yml` in the same change**: Explicitly deferred to `#7330` so this change focuses cleanly on deduplicating the smoke checks.
