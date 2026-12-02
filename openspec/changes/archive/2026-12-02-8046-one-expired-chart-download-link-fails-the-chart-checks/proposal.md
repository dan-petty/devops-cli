# Proposal: #8046

## Why
`devops k8s image-pins` and `devops k8s lint` render chart sources by invoking `helm template` as a child process, which sends one download request for each chart. GitHub release redirects can expire (`618 jwt:expired`) or hit transient HTTP/transport failures (`429`, `502`, `503`, `504`, connection reset/timeout), failing the `K8s` check immediately on the first error.

## What Changes
- Wrap the `helm template` subprocess invocation in `_render_chart` (`src/devops_cli/k8s/image_pins.py`) with a bounded `tenacity` retry loop (up to 3 attempts, exponential backoff with jitter via `clock.sleep`) for transient download failures (`618`, `jwt:expired`, `429`, `502`, `503`, `504`, connection/timeout/EOF errors).
- Keep permanent failures (`404`, chart not found, template errors) at 1 attempt.
- Include the chart reference alongside the status error when all attempts fail so both `devops k8s image-pins` and `devops k8s lint` identify the failing chart and status.
- Add offline regression tests in `tests/k8s/test_image_pins.py`.

## Capabilities
- `k8s-image-pins`: Bounded retry on transient `helm template` download failures with chart and status reporting.
- `k8s-lint`: Inherit the same bounded chart render retry through `_render_chart`.

## Impact
- `src/devops_cli/k8s/image_pins.py`
- `tests/k8s/test_image_pins.py`

## Feasibility
Confirmed against `src/devops_cli/k8s/image_pins.py`: `_render_chart` at line 378 runs `helm template` once without retry and is called by both `application_renders` (`devops k8s image-pins`, line 521) and `_write_application_sources` (`devops k8s lint`, line 448). `tenacity` is already a direct dependency in `pyproject.toml`.

## Existing Tool Considered
`tenacity` (verdict `in-use`, Apache-2.0, already used in `src/devops_cli/http/retry.py` and `src/devops_cli/cloudflare/client.py`) covers bounded retries and exponential backoff with jitter. Custom code is limited to matching transient `helm` stderr strings and reporting the failing chart and status on retry exhaustion.
