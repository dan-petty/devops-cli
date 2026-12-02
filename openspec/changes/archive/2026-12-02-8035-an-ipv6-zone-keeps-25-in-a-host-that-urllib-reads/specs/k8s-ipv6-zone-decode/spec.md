## ADDED Requirements

### Requirement: Cluster host and k8s dial host readers decode IPv6 zone escapes
`cluster_host` and other `urllib.parse` `.hostname` reads feeding socket dials, probes, or scrapes SHALL decode `%25` to `%` in an IPv6 zone while leaving non-zoned IPv6 addresses and hostnames unchanged.

#### Scenario: API server, collector, probe, and scrape URLs with IPv6 zone
- **WHEN** `cluster_host` or a probe/scrape target parser reads `[fe80::1%25eth0]` via `urllib.parse`
- **THEN** `cluster_host` returns `fe80::1%eth0` and generated URLs preserve single-encoded `%25` without double-encoding into `%2525`
