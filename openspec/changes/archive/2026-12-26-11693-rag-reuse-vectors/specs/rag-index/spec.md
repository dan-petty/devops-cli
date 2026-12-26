## MODIFIED Requirements

### Requirement: A run embeds again a file that the store does not hold whole
The run SHALL index again a file whose points hold no `file_hash`, another hash, an older `chunker_version`, more than one version, or fewer points than `file_chunks`, and it SHALL embed each chunk of the file whose vector the store does not hold. It SHALL delete the points of a stored file that the workspace no longer holds, and of a file that gives no chunk.

#### Scenario: One file changed
- **WHEN** a run with a new cache folder indexes a workspace of two files, one of them edited since the store got it
- **THEN** the run embeds only the chunks of the edited file, and the store holds only the new points of that file

#### Scenario: Points with no file hash
- **WHEN** a run with a new cache folder indexes a workspace whose points hold no `file_hash`, and then a second run with a new cache folder indexes it again
- **THEN** the first run embeds each file once, and the second embeds no chunk

#### Scenario: A file that a skipped batch left incomplete
- **WHEN** a run skipped a batch inside `big.py`, and a run with a new cache folder resumes
- **THEN** the resume embeds only the chunks of `big.py` that the store lacks, and no chunk of the other file

#### Scenario: A file deleted from the workspace
- **WHEN** a run with a new cache folder indexes a workspace that no longer holds a file whose points the store holds
- **THEN** the run deletes the points of that file and returns `removed_files` 1

#### Scenario: A file that became empty
- **WHEN** a file of two indexed files is now blank and a run indexes the workspace
- **THEN** the store holds no point of that file, and the points of the other file stay

### Requirement: A new chunker version indexes an unchanged file again
When the version of the chunker is later than the version of the stored points of a file, a run without `--force` SHALL chunk the file again, store each new point, and embed each chunk whose vector the store does not hold. Points of a release that wrote no version SHALL be embedded once. A run that stops before the last file SHALL leave the stored files current, so the next run embeds only the other files.

#### Scenario: An unchanged file after a new version
- **WHEN** a run indexes a file, the version of the chunker goes up, and a second run indexes the same file, with the cache file of the first run or with a new cache folder
- **THEN** the store holds exactly the chunks of the second run, each with the new `chunker_version`

#### Scenario: A run that stopped after the first of two files
- **WHEN** the version goes up, a run stops at the first chunk of the second file, and a run with a new cache folder follows
- **THEN** the second file keeps its old points after the stop, and the last run embeds only the chunks of the second file

#### Scenario: Points with no version
- **WHEN** the points and the cache file of a file hold no chunker version, and two runs follow
- **THEN** the first run embeds the file once, and the second embeds no chunk

### Requirement: A run skips a batch that it cannot embed and indexes the others
The indexer SHALL skip a batch that fails both attempts with a transient error. It SHALL skip a batch whose reply refuses its input with HTTP 400, 413 or 422 after one attempt. It SHALL mark the files of a skipped batch incomplete in the index cache. It SHALL embed the other batches of the run, code and documents alike. It SHALL store the chunks of a skipped batch that take a stored vector. A run that stops because the embedding endpoint is not available SHALL embed no later batch.

#### Scenario: One batch fails each try
- **WHEN** three files are indexed one chunk for each batch, and the embedder fails the batch of `file_b.py` on each try with a 504 reply, a 429 reply or a timeout
- **THEN** the run waits once, raises `EmbeddingsError` with exit status 75 whose message names `file_b.py` and the error, and the index holds `file_a.py` and `file_c.py`

#### Scenario: The endpoint refuses the input of one batch
- **WHEN** three files are indexed one chunk for each batch, and the embedder refuses the batch of one file with HTTP 400, 413 or 422
- **THEN** the run sends that batch once, does not wait, raises `EmbeddingsError` with exit status 1 that names the file, and the index holds the two other files

#### Scenario: A skipped code batch does not stop the documents that follow it
- **WHEN** the run indexes `file_a.py`, `file_b.py` and `guide.md` with one chunk in each batch, and the batch of `file_b.py` times out on each try
- **THEN** the run raises `EmbeddingsError` that names `file_b.py`, and the collection holds `file_a.py` as a code point and `guide.md` as a docs point

#### Scenario: A refused chunk in a batch with stored vectors
- **WHEN** a batch holds a changed chunk of `b.py` that the endpoint refuses, and chunks of `a.py` and `b.py` whose vectors the store holds
- **THEN** the run names only `b.py`, the store holds the new points of the other chunks and the old points of `b.py`, and the next run embeds only the changed chunk and deletes those old points

## ADDED Requirements

### Requirement: Each point holds the key of its vector
The indexer SHALL write `vector_key` in the payload of each point. The key SHALL be the digest of the service that answers, the model name and the text that the embedding request sends, with the prompt of the model. For a direct Ollama request it SHALL also hold the context length.

#### Scenario: A text that holds the prompt of the model
- **WHEN** a model takes the prompt `search_document: `, and the engine gives the keys of a text with and without that prompt
- **THEN** the two keys are equal, because the request sends one text

### Requirement: A run embeds only the chunks whose vector the store does not hold
Before a run embeds a batch, it SHALL read from the store the vectors of the points of the same project and of the files of the batch whose `vector_key` is the key of a chunk of the batch. It SHALL use such a vector for the chunk and SHALL embed only the other chunks. Each payload field SHALL come from the new chunk. A point with no `vector_key` SHALL give no vector. A run with `--force` SHALL embed each chunk.

#### Scenario: A new chunker version and one changed chunk
- **WHEN** two files of five chunks are stored, the version of the chunker goes up, the text of one chunk changes, and a run with a new cache folder follows
- **THEN** the run sends one embedding request with one text, and each point holds the new `chunker_version`

#### Scenario: A chunk that moved to other lines
- **WHEN** a new first line moves each chunk of a file, and a run follows
- **THEN** the run embeds only the new line, and the points are equal to the points that a new store gets, but for the time of the write

#### Scenario: A vector that the payload does not prove
- **WHEN** the stored points hold the key of another model, the key of another provider or no key, and two runs with later chunker versions follow
- **THEN** the first run embeds each chunk once, and the second embeds no chunk

#### Scenario: The same text in another project
- **WHEN** another project holds the same file with the same key, and the points of the project itself hold no key
- **THEN** the run embeds the chunk again

#### Scenario: A forced run
- **WHEN** a run with `--force` follows a run over the same files
- **THEN** it embeds each chunk

#### Scenario: Three batches
- **WHEN** the chunks of two stored files fill three batches of two, one batch of them from the second file, and a run with a later chunker version follows
- **THEN** the run reads one page of two vectors for each batch, and each read names only the file of its batch

### Requirement: The client reads vectors page by page
`QdrantClient.scroll_vectors` SHALL give one named payload key and the dense vector of each point of a collection that matches a payload filter, in pages of `page_size` points. A collection that does not exist SHALL give no vector. A failed request SHALL raise `QdrantClientError`.

#### Scenario: Two keys of three over pages of one
- **WHEN** a collection holds three points of project `app` and three of another project, and the caller reads the vectors of two keys of project `app` with `page_size` 1
- **THEN** the read gives these two keys, each with its vector
