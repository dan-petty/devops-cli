# Design

## Decisions

### Delete the second test of the deleted class

`test_embedding_result_invalid_index_type_and_empty_first` builds `EmbeddingResult`, which is deleted, and tests only its `__getitem__` and `first`. It goes with the class.

### One guard test with a parameter for each module

A single parametrized test names the ten names by module, so a name that returns shows its module in the test id.

## Rejected alternatives

- Keep `EmbeddingResult` for the two tests. Rejected: no code in `src` builds it.
- A new vulture gate. Rejected: out of scope of this deletion.
