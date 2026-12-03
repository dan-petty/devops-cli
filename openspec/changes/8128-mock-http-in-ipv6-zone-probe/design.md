# Design

## Decisions

- **Add the `web: WebFake` fixture to the IPv6 zone probe test.**: The fixture installs the fake HTTP transport and, through its `dns` dependency, the fake name lookup, so the guarded lookup of the scoped literal never runs on a runner without `eth0`.
- **Assert the probe target and the record of the fake name lookup, and assert nothing about the recorded request.**: The fake reads the stdlib answer for a scoped literal before its own answer, and the connect check refuses that answer on a host whose `eth0` interface exists, so the recorded request is empty there; the target and the lookup record read the same on both paths.
- **Leave the network guard and `_is_numeric_host` in `tests/conftest.py` unchanged.**: The `dns` fixture replaces `socket.getaddrinfo` for the test, so the guard never reads the scoped literal; the issue marks that change optional.

## Rejected alternatives

- **Add `WebFake` and also change `_is_numeric_host` in `tests/conftest.py`.**: `tests/support/fakes/dns.py:157:monkeypatch.setattr(socket, "getaddrinfo", fake.getaddrinfo)` replaces the guarded lookup for the test, so the guard never reads the scoped literal and the change would be dead code.
- **Change `_is_numeric_host` only, with no HTTP fake.**: `src/devops_cli/sandbox/probe.py:124:with http_client(EgressLevel.PRIVATE, timeout=httpx2.Timeout(timeout)) as client:` builds a real client when no fake is installed, so the probe would reach the network.
- **Assert `web.requested == ["http://[fe80::1%25eth0]:8080/health"]` in the test.**: `tests/support/fakes/dns.py:120:if (literal := self._literal(name, port)) is not None:` returns the stdlib answer first, and `src/devops_cli/http/egress.py:def _refusal` refuses an answer that carries a scope id, so the fake records no request on a host whose `eth0` interface exists.
- **Assert only `report.results[0].target`, with no fake fixture.**: `tests/support/fakes/http.py:def web` installs the fake transport only when the test asks for the fixture, so a test that asserts the target alone keeps the guarded lookup of `tests/conftest.py:225:def _is_numeric_host(host: Any, resolve: Callable[..., Any] = _ORIG_GETADDRINFO) -> bool:`.
- **Adopt `pytest-httpx` for the HTTP mock.**: The alternatives block of #8128 records the verdict `partly`: it fakes no DNS edge of the network guard and gives no `web.requested` list, and `tests/support/fakes/http.py:class WebFake` already covers the mock.
