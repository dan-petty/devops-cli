# Design

## Decisions
- **Pass `--no-sync` to `uv run` in `_form_failure`**: Instructs `uv` to reuse the existing checkout environment without resolving or writing `uv.lock` while keeping `pytest --collect-only -q` inside the checkout's environment.

## Rejected alternatives
- **Using `uv run --frozen`**: Rejected because `--frozen` requires an existing `uv.lock` and fails in checkouts that have none.
- **Using `uv run --no-project`**: Rejected because it ignores the checkout environment and its dependencies.
- **Invoking `pytest` directly**: Rejected because it could resolve a global `pytest` outside the checkout environment.
