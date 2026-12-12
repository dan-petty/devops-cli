## ADDED Requirements

### Requirement: The Loki client reads a window in backward pages
`read_loki_window` of `src/devops_cli/k8s/logql.py` SHALL read a window of entries from `/loki/api/v1/query_range` in backward pages of `CONST_LOKI_PAGE_LIMIT` (5,000) entries. It SHALL send `start` and `end` as nanosecond Unix epochs and SHALL send no `since` parameter. After a full page it SHALL set the next `end` to the oldest timestamp of the page plus 1 ns and SHALL return each entry one time. It SHALL stop at a page shorter than the page size, or at a page that adds no entry.

#### Scenario: A full first page and a short second page
- **WHEN** the fake Loki answers a full first page and a short second page
- **THEN** the fake records two requests, the second `end` is the oldest timestamp of the first page plus 1 ns, and the read returns each entry one time

#### Scenario: An entry at the oldest timestamp of a page
- **WHEN** the second page holds one entry whose timestamp is the oldest timestamp of the first page
- **THEN** the read returns that entry

#### Scenario: A page that adds no entry
- **WHEN** the second page holds only entries that the read already returned
- **THEN** the read stops and sends no third request

#### Scenario: The page size of a request
- **WHEN** the read runs with the default page size
- **THEN** each request holds `limit` 5000 and `direction` `BACKWARD`
