# rag-status Specification

## Purpose
What `devops ai rag status` shows for each Qdrant collection of the RAG store, and the point of the collection that gives each value of its row.

## Requirements

### Requirement: Last Indexed shows the newest point of the collection

The "Last Indexed" column of `devops ai rag status` SHALL show the `indexed_at` value of the point of the collection with the newest `indexed_at`, from a scroll of one point that Qdrant orders by `indexed_at` with the newest first. When Qdrant refuses that scroll, the column SHALL show `—`, and the other columns of the row SHALL still show their values. Status SHALL NOT write to the store.

#### Scenario: An old first point and a newer later point

- **WHEN** `devops ai rag status` runs, and the first point of the collection `devops_rag` holds `indexed_at` `2026-11-22T04:43:12.093718+00:00` and a later point holds `2026-11-22T14:31:05.512000+00:00`
- **THEN** the row of `devops_rag` shows `2026-11-22 14:31:05` in "Last Indexed", and the output does not hold `04:43:12`

#### Scenario: Qdrant refuses the order

- **WHEN** `devops ai rag status` runs, and the store refuses the scroll that orders by `indexed_at` with `QdrantClientError`, as a collection with no datetime index does
- **THEN** the command exits 0, "Last Indexed" shows `—`, and the row still shows the embedding model and the dimension of the collection

### Requirement: The collections table holds no knowledge-base digest cell

The collections table of `devops ai rag status` SHALL hold the columns Collection, Points, Embedding Model, Dimension, Last Indexed and Status, and SHALL hold no knowledge-base digest cell.

#### Scenario: The row of a collection with two points

- **WHEN** `devops ai rag status` runs against a `FakeQdrantClient` whose collection `devops_rag` holds two points, the first at `indexed_at` `2026-11-22T04:43:12.093718+00:00` and the second at `2026-11-22T14:31:05.512000+00:00`
- **THEN** the command exits 0 and the row of `devops_rag` reads `devops_rag 2 <embedding model> 4 2026-11-22 14:31:05 ok`, with no digest cell

### Requirement: The status shows the live Qdrant server version

The `devops ai rag status` command SHALL show the live Qdrant server version as the row `Qdrant Version` of the status table. When the server does not answer the version request, the row SHALL show `—` and the command SHALL still exit 0.

#### Scenario: Status output holds the server version

- **WHEN** a test runs the `devops ai rag status` command against a fake Qdrant client that reports version `1.20.0`
- **THEN** the table holds the row `Qdrant Version` with the value `1.20.0`

#### Scenario: The server does not answer

- **WHEN** the fake Qdrant client reports the server as offline
- **THEN** the row `Qdrant Version` holds `—` and the command exits 0
