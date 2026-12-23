# Design

## Decisions
Enable `self-repository` with no ignores and replace every `uses: ./.github/` with `uses: $/.github/`.

For the jobs in `publish.yml` and `release-image.yml`:
- `publish.yml` `devcontainer-image` (`$/.github/actions/devcontainer-image`): action supplied by the running workflow commit (on normal release runs, equal to `inputs.sha`).
- `publish.yml` `devcontainer-smoke` (`$/.github/actions/devcontainer-smoke`, `$/.github/actions/image-scan`): actions supplied by the running workflow commit.
- `publish.yml` `images` (`$/.github/workflows/release-image.yml`): reusable workflow supplied by the running workflow commit.
- `release-image.yml` `verify` (`$/.github/actions/image-smoke`, `$/.github/actions/image-scan`): actions supplied by the running workflow commit.

## Rejected alternatives
Keeping `self-repository` disabled or adding ignores would leave workflows vulnerable to running actions from an arbitrary checked-out tree.
