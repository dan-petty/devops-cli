# Tasks

## 1. Mock HTTP in the IPv6 zone probe test

Kind: other. Reads: `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py`, `tests/support/fakes/http.py`, `tests/support/fakes/dns.py`, `tests/conftest.py`. Changes: `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py`.

- [ ] 1.1 In `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py`, add the `web: WebFake` and `dns: DnsFake` parameters to `test_collector_endpoint_and_probe_preserve_single_percent_in_ipv6_zone`, and import `DnsFake` from `tests.support.fakes.dns`. Keep the assertion on `report.results[0].target`. Read the first record of `dns.lookups_of("fe80::1%eth0")` into a local, and assert that its host is `fe80::1%eth0` and its port is 8080. Assert nothing about `web.requested`, because that list depends on whether the host holds an `eth0` interface. The lookup record shows that the guarded socket lookup is replaced by the fake
  - Verification: `$ uv run devops ci test tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py` passes
