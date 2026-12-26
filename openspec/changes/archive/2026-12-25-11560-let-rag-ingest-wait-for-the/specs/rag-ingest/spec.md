# Spec Delta

## ADDED Requirements

### Requirement: The engine of the scheduled ingest waits on the embedding rate limit
`devops ai rag ingest` SHALL resolve its embedding engine with `wait_for_rate_limit`, in the pass over `service.repos` and in the pass of one repository. `devops ai rag index` SHALL keep the default of no wait.

#### Scenario: The engines of ingest and index
- **WHEN** a test builds the embedding engine that the ingest pass resolves and the embedding engine that `devops ai rag index` resolves from the same settings
- **THEN** the engine of the ingest pass has `wait_for_rate_limit` true and the engine of `devops ai rag index` has `wait_for_rate_limit` false

#### Scenario: A pass of one repository
- **WHEN** a test calls the ingestion of one repository with no indexer of its own
- **THEN** the engine that the call resolves has `wait_for_rate_limit` true

### Requirement: An ingest waits the gateway limit and embeds in the same pass
When the gateway answers an embedding batch POST of the ingest with HTTP 429, the engine SHALL wait the `Retry-After` delay, or one 60 s window when the reply gives none, and send the batch again in the same pass, within a 300 s reply budget and at most five attempts. The pass SHALL end with exit 0 and embed each file.

#### Scenario: Two 429 answers in a row
- **WHEN** a test runs `devops ai rag ingest` for a repository of three one-chunk files, and the fake gateway answers HTTP 200 to the dimension probe POST (`input: ["probe"]`), HTTP 429 with `Retry-After: 60` to the first two embedding POSTs of the batch and HTTP 200 to the third
- **THEN** the command exits 0, the three embedding POSTs of the batch each hold the same three texts, `ClockFake` records two waits of 60 s, and the index holds one point for each of the three files

### Requirement: A down gateway stops the ingest after three failed batches in a row
The wait of the ingest SHALL add the status 429 and the 300 s reply budget only: a batch whose gateway answers HTTP 503 SHALL fail each attempt after one POST. The run SHALL stop when three batches in a row fail each attempt with a transient error, and the pass SHALL exit 75.

#### Scenario: The gateway answers 503 after the first batch
- **WHEN** a test runs `devops ai rag ingest` for a repository of 100 one-chunk files with `ai.gateway_concurrency.embedding` at 1, and the fake gateway answers HTTP 200 to the dimension probe POST and to the one embedding POST of the first batch, and HTTP 503 to each later embedding POST of a batch
- **THEN** the command exits 75, the pass sends 7 embedding POSTs of batches, and the index holds the points of the 32 files of the first batch only

### Requirement: The comments and the alert row state the ingest wait
The comment on the batch attempts in `src/devops_cli/ai/rag/indexer.py`, the comment on the wait setting in `src/devops_cli/ai/rag/embeddings.py` and the `RagIngestBehind` row of `k8s/README.md` SHALL state that the scheduled ingest waits on the embedding request limit, and that manual `devops ai rag index` keeps the default of no wait.

#### Scenario: The validators of the comments and the row
- **WHEN** `uv run pre-commit run ruff-check --all-files` and `uv run pre-commit run rumdl-check --all-files` run after the change
- **THEN** both commands exit 0, and the two comments and the row each name the wait of the scheduled ingest and the default of no wait for manual `devops ai rag index`
