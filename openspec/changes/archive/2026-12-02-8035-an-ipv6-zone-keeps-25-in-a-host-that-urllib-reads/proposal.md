# Proposal: #8035

## Why
URL strings represent an IPv6 zone separator `%` as `%25` (RFC 6874), which `urllib.parse.urlparse(...).hostname` does not percent-decode. As a result, `cluster_host()` in `src/devops_cli/k8s/node_port.py` and other host readers parsing URLs with `urllib.parse` returned `fe80::1%25eth0`, causing socket dials and `httpx2.URL` construction to use the literal `25` or double-encode `%25` into `%2525`.

## What Changes
- Add `decode_host_zone(host: str) -> str` (using `urllib.parse.unquote`) in `src/devops_cli/k8s/node_port.py` and call it in `cluster_host`.
- Pass `urllib.parse` `.hostname` reads in `src/devops_cli/k8s/gitea_doctor.py` (`_ssh_host`), `src/devops_cli/sandbox/probe.py` (`_parse_target_endpoint`), and `src/devops_cli/sandbox/metrics.py` (`_build_scrape_url`) through `decode_host_zone` / `unquote`.
- Add unit tests covering `%25` IPv6 zone decoding and unchanged non-zoned/named hosts in `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py` and `tests/sandbox/test_sandbox_prometheus_metrics.py`.

## Capabilities
### New Capabilities
- `k8s-ipv6-zone-decode`: Decode `%25` to `%` on IPv6 zone hosts parsed by `urllib.parse` before socket dials or URL assembly.

## Impact
- `src/devops_cli/k8s/node_port.py` (`decode_host_zone`, `cluster_host`).
- `src/devops_cli/k8s/gitea_doctor.py`, `src/devops_cli/sandbox/probe.py`, `src/devops_cli/sandbox/metrics.py`.
- `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py`, `tests/sandbox/test_sandbox_prometheus_metrics.py`.

## Feasibility
Confirmed against `src/devops_cli/k8s/node_port.py:71`, `src/devops_cli/sandbox/probe.py:456`, `src/devops_cli/sandbox/metrics.py:607`, `src/devops_cli/commands/k8s/networking.py:452`, and `src/devops_cli/k8s/gitea_doctor.py:444-445`.

## Existing Tool Considered
No separate tool needed (alternatives verdict `none`): standard library `urllib.parse.unquote` decodes `%25` in IPv6 zone IDs while leaving non-escaped IPv6 addresses and hostnames unchanged.
