# Design

## Decisions
- **Add `decode_host_zone(host: str) -> str` in `src/devops_cli/k8s/node_port.py` backed by `urllib.parse.unquote`**: Uses standard-library percent-decoding without introducing heavy module imports into `node_port.py`, returning hosts with `%25<zone>` as `%<zone>` while leaving bare IPv6 addresses and hostnames unchanged.
- **Apply percent-decoding across all socket/URL host reads from `urllib.parse`**: Decode `.hostname` in `cluster_host`, `gitea_doctor._ssh_host`, `sandbox/probe.py` `_parse_target_endpoint`, and `sandbox/metrics.py` `_build_scrape_url`.

## Rejected alternatives
- **Manual `str.replace("%25", "%")`**: Rejected because it ignores general percent-encoding rules.
- **Importing `devops_cli.http.urls` in `node_port.py`**: Rejected to keep `node_port.py` free of `httpx2` at import time (`startup-imports` budget).
