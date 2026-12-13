# Spec Delta

## MODIFIED Requirements

### Requirement: A search asks for k points
`SemanticRetriever.search` SHALL give Qdrant a limit of `k + 2` in a hybrid search, where `2` is the tie margin `CONST_RAG_RRF_TIE_MARGIN`, and a limit that equals the `k` of the search in a dense-only search, with `k` no more than `CONST_RAG_MAX_TOP_K`. It SHALL give no score threshold in the hybrid and in the dense-only query. `doc_classes` SHALL be a server-side filter on `doc_class`.

#### Scenario: The limit and the fields
- **WHEN** a retriever searches with `top_k` 3, hybrid and then dense-only
- **THEN** the hybrid call of the client holds limit 5 and the dense-only call holds limit 3
- **AND** both calls hold no score threshold and the payload keys of `CONST_RAG_RESULT_PAYLOAD_FIELDS`, and only the first holds the query text

#### Scenario: Document classes
- **WHEN** a collection holds a `hand-written`, a `generated` and a `tool-owned` document, and a search gives `doc_classes` of `hand-written` and `generated`
- **THEN** it returns the first two documents
