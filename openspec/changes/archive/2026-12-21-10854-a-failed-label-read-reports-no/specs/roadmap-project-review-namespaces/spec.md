## ADDED Requirements

### Requirement: A failed read of the namespace labels is an error
When the read of the labels of the repository fails, each fact that holds `{namespaces}` SHALL have the status `error`, and its reason SHALL give the error of the read. The reason SHALL NOT be the text of a missing label. The other facts of the review SHALL be read. When `prometheus.url` has no value, each such fact SHALL be `skipped`, and the reason SHALL name the setting `prometheus.url`.

#### Scenario: A 503 answer to the read of the labels
- **WHEN** the fixture Prometheus answers the read of the labels with the status 503, or with a page that is not JSON
- **THEN** each fact that holds `{namespaces}` is `error`, its reason holds the error of the read and not the text of a missing label, and a fact with no `{namespaces}` is `ok`

#### Scenario: No address of Prometheus
- **WHEN** `prometheus.url` has no value, `loki.url` is set and a Loki fact holds `{namespaces}`
- **THEN** the fact is `skipped`, its reason names `prometheus.url`, and the review sends no request
