# Proposal

## Why

The IPv6 zone probe test of #8128 installs no HTTP fake, so the network guard reads the scoped literal `fe80::1%eth0` as an external DNS name on a runner without `eth0`, and shard 6 fails at teardown.

## What Changes

- Add the `web: WebFake` and `dns: DnsFake` parameters to `test_collector_endpoint_and_probe_preserve_single_percent_in_ipv6_zone` in `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py`, so the probe takes the fake HTTP transport and the fake name lookup.
- Keep the assertion on `report.results[0].target`, which reads the same on the refused path and on the answered path of the fake.
- Assert that the fake name lookup read the scoped host `fe80::1%eth0` at port 8080, and assert nothing about the recorded request: that request depends on whether the host holds an `eth0` interface.
- Deviation from the issue: the issue asks for an assertion on `web.requested`. That list is empty on a host that has an `eth0` interface, because the connect check refuses a scoped answer. This change asserts the probe target and the fake lookup record instead, and the issue text is not met as written.
- The change carries no spec delta: it changes one test module, and no behavior that a consumer observes changes.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Tests: `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py`

## Feasibility

- The `probes` answer confirms the two cited paths at the staging commit, word for word: "The path `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py` is a file of the staging commit." and "The path `tests/conftest.py` is a file of the staging commit."
- The premise of #8128 holds: `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py:def test_collector_endpoint_and_probe_preserve_single_percent_in_ipv6_zone` takes `process_fake` only, and its `run_sandbox_probes` call installs no HTTP fake.
- The tool `read_file` on `tests/conftest.py` lines 358 to 390 showed the guard rule: `tests/conftest.py:366:_is_loopback(_host_name(host)) or _is_numeric_host(host, orig_getaddrinfo)` runs inside `_needs_no_dns`, and `tests/conftest.py:390:raise socket.gaierror(socket.EAI_NONAME, _refused_dns_message(_host_name(host)))` raises the `dns:` message of the issue.
- The same read showed the literal rule: `tests/conftest.py:232:resolve(host, None, flags=socket.AI_NUMERICHOST)` inside `tests/conftest.py:225:def _is_numeric_host(host: Any, resolve: Callable[..., Any] = _ORIG_GETADDRINFO) -> bool:` returns False on a runner that holds no `eth0` interface, so the guard records `dns:fe80::1%eth0`.
- The `web` fixture removes that lookup: `tests/support/fakes/http.py:def web` takes the `dns` fixture, and `tests/support/fakes/dns.py:157:monkeypatch.setattr(socket, "getaddrinfo", fake.getaddrinfo)` replaces the guarded lookup for the test.
- The tool `read_file` on `tests/support/fakes/dns.py` showed the record and the fallback: `tests/support/fakes/dns.py:117:self.lookups.append(Lookup(name, port))` records every lookup before the literal read, and `tests/support/fakes/dns.py:120:if (literal := self._literal(name, port)) is not None:` returns the stdlib literal answer first, from `tests/support/fakes/dns.py:31:_STDLIB_GETADDRINFO = socket.getaddrinfo`.
- The `web` fixture sets the fallback answer for a name that the literal lookup does not read: `tests/support/fakes/http.py:176:dns.answer_every_name()`.
- The record of the fake name lookup reads the same on both hosts: the fake at `tests/support/fakes/dns.py:70:class DnsFake` records the lookup, and `tests/support/fakes/http.py:164:vet_addresses(request.url.host, request.url.port or 0, level)` runs on each probe request before the fake records it.
- The recorded request is host-dependent, so the test does not assert it: `src/devops_cli/http/egress.py:def _refusal` refuses the scoped answer of a host that holds `eth0` with `src/devops_cli/http/egress.py:145:return "a scoped IPv6 address"`, as `tests/http/test_http_egress.py:def test_a_scoped_ipv6_address_fails_closed_at_every_level` shows for the same rule.
- The probe keeps the target on the refused path: `src/devops_cli/sandbox/probe.py:137:except SSRFBlockedError as exc:` returns a result with `src/devops_cli/sandbox/probe.py:140:target=url,`, the same target the answered path records.
- `run_sandbox_probes` needs a client of the HTTP entry point, and the `web` fixture gives that client the fake transport through `src/devops_cli/http/entry.py:def install_transport`: the probe builds it at `src/devops_cli/sandbox/probe.py:124:with http_client(EgressLevel.PRIVATE, timeout=httpx2.Timeout(timeout)) as client:`. The call needs no checkout, no cluster and no network.
- `collector_endpoint` needs a cluster read, and the test gives it the `process_fake` stand-in, so that call needs no checkout, no client and no network.
- The verify command `uv run devops ci test tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py` needs a checkout of the repository, and it needs no client, no cluster and no network.
- The verify program is `pytest`, a runner tool of the image; a failed run is the failure class `test`, whose action is `repair`. The pod settings apply: `readOnlyRootFilesystem: true`, `runAsNonRoot: true`, `capabilities.drop: ALL`, `allowPrivilegeEscalation: false`, `seccompProfile: RuntimeDefault`.
- The first check of the implementation is `uv run devops ci test tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py` in a checkout of the staged commit, and a second run gives the same answer.
- This plan answers the finding: each `tests/support/fakes/dns.py` citation quotes the text of its line in a code span, and the plan gives no symbol citation whose keyword the staged file does not define.
- The tool `references` for `test_collector_endpoint_and_probe_preserve_single_percent_in_ipv6_zone` listed one file, `tests/sandbox/test_k8s_ipv6_and_proxy_boundaries.py` at line 485, and that file is the one file of the group.

## Existing Tool Considered

The `WebFake` class in `tests/support/fakes/http.py` and its `web` fixture cover the HTTP mock, and `pytest` runs the test. The alternatives check of #8128 records the verdict `partly` for `pytest-httpx`: it fakes no DNS edge of the network guard and gives no `web.requested` list. No new library is needed.

## Dependencies

None.
