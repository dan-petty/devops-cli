## MODIFIED Requirements

### Requirement: Each point holds the hash and the chunk count of its file
The indexer SHALL write two keys in the payload of each point. The key `file_hash` holds the content hash of the whole file of the chunk. The key `file_chunks` holds the count of the chunks of that version of the file in the collection.

#### Scenario: A file of two chunks
- **WHEN** a run embeds a file whose text gives two chunks
- **THEN** each of the two points holds the content hash of the file as `file_hash` and `2` as `file_chunks`

### Requirement: A cache miss reads the file state of the project from the store
When the cache file does not hold the content hash of a file, the run SHALL read the file state of its project from the store once. It SHALL use one paged scroll of `file_path`, `file_hash` and `file_chunks` of the collection, in pages of 10,000 points. A run whose cache file holds the hash of each file SHALL read nothing from the store. A failed read SHALL stop the run before it embeds a chunk.

#### Scenario: The cache file holds every file
- **WHEN** a second run with the same cache folder indexes a workspace with no change
- **THEN** the run makes no scroll of the file state and embeds no chunk

#### Scenario: The store read fails
- **WHEN** the scroll of the file state raises `QdrantClientError` in a run with a new cache folder
- **THEN** the run raises that error and embeds no chunk

#### Scenario: The size of a page
- **WHEN** a run with a new cache folder indexes a workspace whose files the store already holds
- **THEN** the client records one `scroll_payloads` call with `page_size` 10,000 and the keys `file_path`, `file_hash` and `file_chunks`

## REMOVED Requirements

### Requirement: A run skips a batch that it cannot embed
**Reason**: The same rule continues under the title `A run skips a batch that it cannot embed and indexes the others`. OpenSpec cannot rename a scenario of a modified requirement, and one scenario title names the docs collection that does not exist.

## ADDED Requirements

### Requirement: A run skips a batch that it cannot embed and indexes the others
The indexer SHALL skip a batch that fails both attempts with a transient error. It SHALL skip a batch whose reply refuses its input with HTTP 400, 413 or 422 after one attempt. It SHALL mark the files of a skipped batch incomplete in the index cache. It SHALL embed the other batches of the run, code and documents alike. A run that stops because the embedding endpoint is not available SHALL embed no later batch.

#### Scenario: One batch fails each try
- **WHEN** three files are indexed one chunk for each batch, and the embedder fails the batch of `file_b.py` on each try with a 504 reply, a 429 reply or a timeout
- **THEN** the run waits once, raises `EmbeddingsError` with exit status 75 whose message names `file_b.py` and the error, and the index holds `file_a.py` and `file_c.py`

#### Scenario: The endpoint refuses the input of one batch
- **WHEN** three files are indexed one chunk for each batch, and the embedder refuses the batch of one file with HTTP 400, 413 or 422
- **THEN** the run sends that batch once, does not wait, raises `EmbeddingsError` with exit status 1 that names the file, and the index holds the two other files

#### Scenario: A skipped code batch does not stop the documents that follow it
- **WHEN** the run indexes `file_a.py`, `file_b.py` and `guide.md` with one chunk in each batch, and the batch of `file_b.py` times out on each try
- **THEN** the run raises `EmbeddingsError` that names `file_b.py`, and the collection holds `file_a.py` as a code point and `guide.md` as a docs point

### Requirement: A run reports one name for each count
`WorkspaceIndexer.index_workspace` SHALL return a mapping with the keys `indexed_files`, `total_chunks`, `removed_files` and `skipped_files`, and no other key, on the first run and on each later run.

#### Scenario: The keys of two runs
- **WHEN** a workspace is indexed twice with the same indexer
- **THEN** each result holds exactly those four keys

### Requirement: The index command stores the visibility that GitHub reports
`devops ai rag index <path>` SHALL ask GitHub for the visibility of a git checkout only when its origin is on the host `github.com`. It SHALL store `public` for a public repository, and `private` for each other answer and for a failed read of GitHub.

#### Scenario: The answers of GitHub
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `owner/closed` on `github.com`, and `gh api repos/owner/closed` answers `public`, `private`, `internal`, a failed call, or text that is no JSON
- **THEN** the points hold `visibility` `public`, `private`, `private`, `private` and `private`, and the only `gh` call is `api repos/owner/closed`

### Requirement: The index command asks GitHub nothing when it has no repository to ask
A failed git call inside a path that holds a `.git` entry SHALL store `private`. Three kinds of path SHALL store `public`: a path with no `.git` entry, a checkout with no origin, and a checkout whose origin is on another host. The command SHALL ask GitHub nothing for them.

#### Scenario: A folder with no checkout
- **WHEN** `devops ai rag index` runs on a folder that holds no `.git` entry
- **THEN** the points hold `visibility` `public`, and the run makes no `gh` call

#### Scenario: A checkout with no origin
- **WHEN** `devops ai rag index` runs on a checkout that has no origin
- **THEN** the points hold `visibility` `public`, and the run makes no `gh` call

#### Scenario: An origin on another host
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `https://git.example.com/owner/closed.git`
- **THEN** the points hold `visibility` `public`, and the run makes no `gh` call

#### Scenario: A git call that fails
- **WHEN** `devops ai rag index` runs on a path that holds a `.git` entry, and the git call that reads the origin fails
- **THEN** the points hold `visibility` `private`, and the run makes no `gh` call

### Requirement: A private stamp on a name with no slash prints a warning
`devops ai rag index` SHALL print a warning when it stores `private` for a project name that holds no slash. The warning SHALL say that no task repository has that name, so no search reads those points.

#### Scenario: A private project with a bare name
- **WHEN** `devops ai rag index` stores `private` for the project `closed`
- **THEN** the output holds a warning that names `closed` and says that no search reads its points

#### Scenario: A private project with an owner and a name
- **WHEN** `devops ai rag index` stores `private` for the project `owner/closed`
- **THEN** the output holds no such warning
