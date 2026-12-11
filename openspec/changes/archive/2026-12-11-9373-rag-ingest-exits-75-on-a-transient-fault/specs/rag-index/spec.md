## RENAMED Requirements

- FROM: `### Requirement: A run with a skipped batch exits 1 at the end`
- TO: `### Requirement: A run with a skipped batch exits at the end`

## MODIFIED Requirements

### Requirement: A run with a skipped batch exits at the end
After it saves the cache and the counts, a run that skipped a batch SHALL raise `EmbeddingsError` with the first error and each file that it did not index. The exit status is 75 when no skipped batch had a refused input, and 1 otherwise. The next run without `--force` SHALL embed those files again.

#### Scenario: The next run embeds the skipped file
- **WHEN** the embedder fails the batch of `file_b.py` on each try, and answers again after that run
- **THEN** a run without `--force` indexes `file_b.py` only
