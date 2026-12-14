## MODIFIED Requirements

### Requirement: A search sees the public points and the points of the task repository

`SemanticRetriever.search` and `SemanticRetriever.retrieve_context` SHALL return a point only when its `visibility` is `public` or its `project_name` is the task repository of the run. A point with no `visibility`, or with another value such as `internal`, SHALL stay hidden unless its `project_name` is the task repository. A search with no task repository SHALL return public points only. The rule SHALL hold for each ranking and for the fusion of them.

#### Scenario: No task repository

- **WHEN** the collection holds a public point and a private point of `org/a` and of `org/b`, and a search runs outside any run scope
- **THEN** the search returns the two public points and no private point

#### Scenario: A task repository

- **WHEN** a search of the same collection runs in the run scope of `org/a`
- **THEN** the search returns the public points of both projects and the private point of `org/a`, and returns no private point of `org/b`

#### Scenario: A point that only one ranking finds

- **WHEN** one private point of `org/b` matches the query term but not the vector, another matches the vector but not the term, and the run scope is `org/a`
- **THEN** the search returns neither point

#### Scenario: A point with no visibility or an internal one

- **WHEN** `org/b` holds a point with no `visibility` and a point with `visibility` `internal`
- **THEN** a search in the run scope of `org/a` returns neither point, and a search in the run scope of `org/b` returns both

#### Scenario: A dense-only search

- **WHEN** a search runs with `hybrid=False` in the run scope of `org/a`
- **THEN** it returns the public points of both projects and the private point of `org/a`, and no private point of `org/b`

### Requirement: The fusion query sends the access filter in each prefetch

The fusion query SHALL send the same filter in each of its prefetches: the dense prefetch, the lexical text prefetch, and the identifier text prefetch when the query holds a code identifier. Its root SHALL hold no `should`. Qdrant concatenates the `should` list of the root filter with the `should` list of a prefetch filter, so two flat `should` groups join by OR (qdrant/qdrant#10594). The access filter SHALL stay nested inside `must`, where it joins the other conditions by AND.

#### Scenario: The fusion query

- **WHEN** `QdrantClient.search_points` runs a hybrid search against `serving_qdrant()` with the filter `any_of` of `visibility = public` and `project_name = org/a`, `language = go` and `must_not` of `default_excluded`
- **THEN** each prefetch of the `POST /collections/devops_rag/points/query` body holds `must` of one `should` group with the two access conditions and the `language` condition, and `must_not` of `default_excluded`
- **AND** the root of the body holds no `should`

#### Scenario: A fusion query with an identifier

- **WHEN** `QdrantClient.search_points` runs a hybrid search with `query_text` `exact_identifier` and the same filter
- **THEN** each of the three prefetches holds the access filter, and the root holds no `should`

#### Scenario: The retriever over the real client

- **WHEN** a `SemanticRetriever` over the real client searches with `project` `org/a` and `language` `python` in the run scope of `org/a`
- **THEN** each prefetch filter equals `must` of the access filter, the `project_name` condition and the `language` condition, with `must_not` of `default_excluded`
