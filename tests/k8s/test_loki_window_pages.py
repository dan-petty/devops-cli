"""The backward page read of the Loki client, `read_loki_window` (#8977).

Each test serves the pages from a fake Loki that answers only the entries of `start <= ts < end`,
newest first, up to `limit`, as `/loki/api/v1/query_range` answers them.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx2

from devops_cli.k8s.logql import LogEntry, parse_logql_query, read_loki_window
from tests.support.fakes.http import WebFake

_LOKI = "http://loki.example.com:3100"
_QUERY = parse_logql_query('{service_name="devops-cli"} |= "cli_usage_error"')
_START = datetime(2026, 11, 20, tzinfo=UTC)
_END = datetime(2026, 11, 28, tzinfo=UTC)
_AT_12 = int(datetime(2026, 11, 27, 12, tzinfo=UTC).timestamp()) * 1_000_000_000
_AT_11 = int(datetime(2026, 11, 27, 11, tzinfo=UTC).timestamp()) * 1_000_000_000
_AT_10 = int(datetime(2026, 11, 27, 10, tzinfo=UTC).timestamp()) * 1_000_000_000


def _serve(web: WebFake, entries: list[tuple[int, str]]) -> None:
    """Answer each `query_range` request with the newest `limit` entries inside its bounds."""

    def handler(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != "/loki/api/v1/query_range":
            return None
        params = request.url.params
        start, end, limit = int(params["start"]), int(params["end"]), int(params["limit"])
        inside = sorted(
            ((ts, line) for ts, line in entries if start <= ts < end), key=lambda item: item[0]
        )
        page = inside[::-1][:limit]
        return httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "streams",
                    "result": [
                        {
                            "stream": {"service_name": "devops-cli"},
                            "values": [[str(ts), line] for ts, line in page],
                        }
                    ],
                },
            },
        )

    web.serve(handler)


def _read(entries: list[tuple[int, str]], *, page_limit: int) -> list[LogEntry]:
    return list(
        read_loki_window(
            _QUERY, _LOKI, start=_START, end=_END, page_limit=page_limit, end_inclusive=False
        )
    )


def test_a_full_page_then_a_short_page_returns_each_entry_once(web: WebFake) -> None:
    """The second `end` is the oldest timestamp of the first page plus 1 ns."""
    _serve(web, [(_AT_12, "newest"), (_AT_11, "oldest")])

    returned = _read([(_AT_12, "newest"), (_AT_11, "oldest")], page_limit=2)

    second = web.sent[1].url.params
    assert (len(web.sent), [entry.line for entry in returned]) == (2, ["newest", "oldest"])
    assert second["end"] == str(_AT_11 + 1)


def test_an_entry_at_the_oldest_timestamp_of_a_page_is_returned(web: WebFake) -> None:
    """A group of entries that share the oldest timestamp crosses the page boundary."""
    entries = [(_AT_12, "newest"), (_AT_11, "tied-first"), (_AT_11, "tied-second")]
    _serve(web, entries)

    returned = _read(entries, page_limit=2)

    assert sorted(entry.line for entry in returned) == ["newest", "tied-first", "tied-second"]


def test_a_page_that_adds_no_entry_stops_the_read(web: WebFake) -> None:
    """A timestamp group larger than the page size stops the read instead of looping."""
    entries = [(_AT_12, "one"), (_AT_12, "two")]
    _serve(web, entries)

    returned = _read(entries, page_limit=2)

    assert (len(web.sent), len(returned)) == (2, 2)


def test_each_request_asks_for_the_page_size_and_reads_backward(web: WebFake) -> None:
    """The default page size is 5000, and every request sends `start` and `end` and no `since`."""
    entries = [(_AT_12, "one"), (_AT_11, "two"), (_AT_10, "three")]
    _serve(web, entries)

    _read(entries, page_limit=5000)

    params = web.sent[0].url.params
    assert (params["limit"], params["direction"], "since" in params) == ("5000", "BACKWARD", False)
    assert (params["start"], params["end"]) == (
        str(int(_START.timestamp()) * 1_000_000_000),
        str(int(_END.timestamp()) * 1_000_000_000),
    )
