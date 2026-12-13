## MODIFIED Requirements

### Requirement: A run skips a batch that it cannot embed
The indexer SHALL skip a batch that fails both attempts with a transient error, and a batch whose reply refuses its input with HTTP 400, 413 or 422 after one attempt. It SHALL mark the files of a skipped batch incomplete in the index cache, and SHALL embed the other batches of the run, code and documents alike. A run that stops because the embedding endpoint is not available SHALL embed no later batch.

#### Scenario: One batch fails each try
- **WHEN** three files are indexed one chunk for each batch, and the embedder fails the batch of `file_b.py` on each try with a 504 reply, a 429 reply or a timeout
- **THEN** the run waits once, raises `EmbeddingsError` with exit status 1 whose message names `file_b.py` and the error, and the index holds `file_a.py` and `file_c.py`

#### Scenario: The endpoint refuses the input of one batch
- **WHEN** three files are indexed one chunk for each batch, and the embedder refuses the batch of one file with HTTP 400, 413 or 422
- **THEN** the run sends that batch once, does not wait, raises `EmbeddingsError` with exit status 1 that names the file, and the index holds the two other files

#### Scenario: A skipped code batch does not stop the docs collection
- **WHEN** the run indexes `file_a.py`, `file_b.py` and `guide.md` with one chunk in each batch, and the batch of `file_b.py` times out on each try
- **THEN** the run raises `EmbeddingsError` that names `file_b.py`, and the collection holds `file_a.py` as a code point and `guide.md` as a docs point

### Requirement: Each point holds the hash and the chunk count of its file
The indexer SHALL write in the payload of each point the key `file_hash`, the content hash of the whole file of the chunk, and the key `file_chunks`, the count of the chunks of that version of the file in the collection.

#### Scenario: A file of two chunks
- **WHEN** a run embeds a file whose text gives two chunks
- **THEN** each of the two points holds the content hash of the file as `file_hash` and `2` as `file_chunks`

### Requirement: A cache miss reads the file state of the project from the store
When the cache file does not hold the content hash of a file, the run SHALL read the file state of its project from the store once, with one paged scroll of `file_path`, `file_hash` and `file_chunks` of the collection, in pages of 10,000 points. A run whose cache file holds the hash of each file SHALL read nothing from the store. A failed read SHALL stop the run before it embeds a chunk.

#### Scenario: The cache file holds every file
- **WHEN** a second run with the same cache folder indexes a workspace with no change
- **THEN** the run makes no scroll of the file state and embeds no chunk

#### Scenario: The store read fails
- **WHEN** the scroll of the file state raises `QdrantClientError` in a run with a new cache folder
- **THEN** the run raises that error and embeds no chunk

#### Scenario: The size of a page
- **WHEN** a run with a new cache folder indexes a workspace whose files the store already holds
- **THEN** the client records one `scroll_payloads` call with `page_size` 10,000 and the keys `file_path`, `file_hash` and `file_chunks`

## ADDED Requirements

### Requirement: A run reports one name for each count
`WorkspaceIndexer.index_workspace` SHALL return a mapping with the keys `indexed_files`, `total_chunks`, `removed_files` and `skipped_files`, and no other key, on the first run and on each later run.

#### Scenario: The keys of two runs
- **WHEN** a workspace is indexed twice with the same indexer
- **THEN** each result holds exactly those four keys

### Requirement: The index command stores the visibility that GitHub reports
`devops rag index <path>` SHALL store the visibility of a git checkout with a GitHub origin as `read_repo_visibility` gives it: `public` for a public repository, and `private` for each other value and for a failed read. A path that is no git checkout with a GitHub origin SHALL keep `public`, and the command SHALL ask GitHub nothing for it.

#### Scenario: The answers of GitHub
- **WHEN** `devops rag index` runs on a checkout whose origin is `owner/closed`, and `gh api repos/owner/closed` answers `public`, `private`, `internal`, a failed call, or text that is no JSON
- **THEN** the points hold `visibility` `public`, `private`, `private`, `private` and `private`, and the only `gh` call is `api repos/owner/closed`

#### Scenario: A folder with no checkout
- **WHEN** `devops rag index` runs on a folder that is no git checkout
- **THEN** the points hold `visibility` `public`, and the run makes no `gh` call
