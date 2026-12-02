# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py` and `tests/sandbox/test_sandbox_prometheus_metrics.py` for `%25` IPv6 zone decoding
  - Verification: `$ uv run devops ci test tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py tests/sandbox/test_sandbox_prometheus_metrics.py`
- [x] 1.2 Implement `decode_host_zone` in `src/devops_cli/k8s/node_port.py` and decode `.hostname` across `k8s` dial, probe, and scrape host readers
  - Verification: `$ uv run devops ci test tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py tests/sandbox/test_sandbox_prometheus_metrics.py tests/sandbox/test_sandbox_probe.py tests/k8s/test_gitea_doctor.py`
