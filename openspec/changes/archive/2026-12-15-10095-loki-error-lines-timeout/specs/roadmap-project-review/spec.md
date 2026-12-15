## ADDED Requirements

### Requirement: Time-sliced long regex Loki metric queries
`read_loki()` SHALL split additive regex or multi-stream `count_over_time(... [<N>s])` metric queries (with optional outer `topk(k, ...)`) whose range exceeds 12 hours (`43200s`) into contiguous slices of at most 12 hours, sum matching label vectors across all slices, and apply `topk(k)` after summation.

#### Scenario: Seven-day topk regex count_over_time query is sliced and summed accurately
- **WHEN** `read_loki()` executes `topk(2, sum by (namespace, container) (count_over_time({namespace=~"a|b"} |~ "(?i)error" [172800s])))` at window end `at`.
- **THEN** `read_loki()` sends 4 contiguous `43200s` sub-queries without outer `topk`, sums values per `(namespace, container)` across all 4 slices, returns only the top 2 combined series sorted descending, and records 4 Loki reads.
