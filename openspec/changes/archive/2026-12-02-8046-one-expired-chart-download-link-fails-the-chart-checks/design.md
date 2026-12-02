# Design

## Decisions
- **Retry inside `_render_chart` with `tenacity.Retrying`**: Both `devops k8s image-pins` (`application_renders`) and `devops k8s lint` (`_write_application_sources`) call `_render_chart`. Retrying the `helm template` subprocess there covers both commands uniformly without duplicating retry loops.
- **Retry up to 3 attempts with `wait_exponential_jitter` and `clock.sleep`**: Gives two retry attempts if a cached GitHub signed redirect expires, while using `devops_cli.core.clock.sleep` so test suites with `ClockFake` run deterministically without real waits.
- **Report chart (`command[:4]`) when retries exhaust**: `_render_chart` previously logged `command[:3]` (`helm template <app>`), omitting the chart source (`command[3]`). Including `command[:4]` in exhausted-retry errors guarantees both chart and status appear even when `helm` stderr omits the chart name, while keeping permanent failure formatting unchanged.

## Rejected alternatives
- **Add 618 to `ReadRetryTransport`**: `helm template` downloads charts in its own subprocess and bypasses `httpx2`.
- **Download charts in Python with `httpx2`**: Reimplements Helm's chart index and OCI resolution unnecessarily.
- **Retry on every non-zero exit code**: Wastes attempts on permanent template errors or missing charts.
