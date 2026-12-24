## ADDED Requirements

### Requirement: Each successful embedding batch goes to the disk cache
The embeddings engine SHALL write the vectors of each successful batch to the disk cache when the batch reply arrives, before it sends another batch of the same call, so a call that fails keeps every batch that answered. The write SHALL use the existing model key and text key of the disk cache.

#### Scenario: Resume after a rate limit
- **WHEN** a fake gateway answers HTTP 429 after the first N batches of the first `embed_texts` call and answers HTTP 200 to every batch of the second call, and a disk cache is configured
- **THEN** the first `embed_texts` call raises an `EmbeddingsError`, and the second `embed_texts` call with the same texts sends only the batches after the first N and returns the vectors of all texts
