# roadmap-read-api Specification

## ADDED Requirements

### Requirement: Run routes
The roadmap Service SHALL serve `GET /api/v1/roadmap/runs`, newest run first, with the filters `repo`, `item`, `row` and `since`, the cursor and the limit of the other list routes, and `GET /api/v1/roadmap/runs/{run_id}` with the required query `repo`. Both routes SHALL use the token check and `ValkeyReader`. Each served record SHALL hold `repo` and, when `grafana.url` is set, a Tempo link and a Loki link that select the Job name and the time window of the run.

#### Scenario: A client lists and reads runs
- **WHEN** a client with a valid token lists the stage runs of item 42, then reads a known and an unknown run id
- **THEN** the list holds only those runs with the newest first, the known id answers 200 with its links, and the unknown id answers 404
