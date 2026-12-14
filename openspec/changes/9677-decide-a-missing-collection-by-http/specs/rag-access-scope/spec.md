## ADDED Requirements

### Requirement: A count decides a missing collection on the HTTP status
`count_points` SHALL decide that a collection does not exist on the HTTP 404 status of the answer of the store, and never on the words of the answer. A 404 SHALL give 0. An answer with another error status SHALL raise `QdrantClientError`.

#### Scenario: A 500 whose body holds the words of a missing collection
- **WHEN** the store answers `count_points` with HTTP 500 and a body that says "not found" and "404"
- **THEN** `count_points` raises `QdrantClientError` and gives no count

#### Scenario: A 404
- **WHEN** the store answers `count_points` with HTTP 404
- **THEN** `count_points` gives 0 and raises no error

### Requirement: A collection info decides a missing collection on the HTTP status
`get_collection_info` SHALL decide that a collection does not exist on the HTTP 404 status of the answer of the store, and never on the words of the answer. A 404 SHALL give an empty answer. An answer with another error status SHALL raise `QdrantClientError`.

#### Scenario: A 500 whose body holds the words of a missing collection
- **WHEN** the store answers `get_collection_info` with HTTP 500 and a body that says "not found" and "404"
- **THEN** it raises `QdrantClientError` and gives no answer

#### Scenario: A 404
- **WHEN** the store answers `get_collection_info` with HTTP 404
- **THEN** it gives `{}` and raises no error

### Requirement: A delete decides a missing collection on the HTTP status
`delete_collection` SHALL decide that a collection does not exist on the HTTP 404 status of the answer of the store, and never on the words of the answer. A 404 SHALL give `True`, because the collection is not there. An answer with another error status SHALL raise `QdrantClientError`, and the caller SHALL NOT read the collection as deleted.

#### Scenario: A 500 whose body holds the words of a missing collection
- **WHEN** the store answers `delete_collection` with HTTP 500 and a body that says "not found" and "404"
- **THEN** it raises `QdrantClientError` and gives no answer

#### Scenario: A 404
- **WHEN** the store answers `delete_collection` with HTTP 404
- **THEN** it gives `True` and raises no error

### Requirement: The local mode names a missing collection with its ValueError
The local mode of the client carries no HTTP status. There `count_points` and `get_collection_info` SHALL give their missing result for a `ValueError` of exactly that class, which is the error that the local client raises for a collection that it does not hold. An error of another class, such as a `RuntimeError` or a `KeyError`, SHALL raise `QdrantClientError`, whatever its words.

#### Scenario: The local mode with a missing collection
- **WHEN** the local mode of the client raises `ValueError` with the words "not found" for `count_points` and for `get_collection_info`
- **THEN** `count_points` gives 0 and `get_collection_info` gives `{}`

#### Scenario: Another class of error with the same words
- **WHEN** the client raises a `RuntimeError` or a `KeyError` whose text says "404 not found" for each of the three reads
- **THEN** each read raises `QdrantClientError`
