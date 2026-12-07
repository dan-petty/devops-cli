# Delta Spec: embedding-batch-size

## MODIFIED Requirements

### Requirement: A batch larger than the size in use does not halve it
The engine SHALL NOT halve the batch size for a slow or timed-out batch that holds more texts than the batch size in use. An earlier decrease applies to that batch, so the parallel batches of one size halve the size once.

#### Scenario: Parallel slow batches halve the size once
- **WHEN** the batch size is 4 texts, one call embeds 8 texts in two batches that two workers send in parallel, and each reply takes longer than the latency threshold
- **THEN** the next call sends batches of 2 texts

#### Scenario: Parallel batches that time out on an Ollama node halve the size once
- **WHEN** the batch size is 4 texts, one call embeds 8 texts in two batches that two workers send in parallel, and the first request of each batch times out
- **THEN** the engine sends each batch again as two batches of 2 texts, and the next call sends batches of 2 texts

#### Scenario: Parallel gateway batches that time out halve the size once
- **WHEN** the batch size at the gateway is 4 texts, one call embeds 8 texts in two parallel batches, and each timed-out request reaches the engine after the batch timeout
- **THEN** the call raises a transient `EmbeddingsError`, and the next call sends batches of 2 texts
