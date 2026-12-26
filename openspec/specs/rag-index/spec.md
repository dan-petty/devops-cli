# rag-index Specification

## Purpose
The workspace indexer of `devops ai rag index`: which files of a directory it embeds into the one RAG collection, and how one index run handles an embedding batch that fails.

## Requirements

### Requirement: The indexer leaves out vendored files
`WorkspaceIndexer.collect_files` SHALL leave out each file that the `.gitattributes` of the working tree set `linguist-vendored` to `set` or `true`. A file marked `linguist-generated` SHALL stay. One `git check-attr` call SHALL read the attributes of all the files of one walk. A directory outside a git work tree SHALL keep all its files.

#### Scenario: A vendored and a generated file
- **WHEN** a git work tree holds `main.py`, `vocab.tiktoken`, `reference.md` and `kept.py`, and its `.gitattributes` holds `*.tiktoken linguist-vendored`, `reference.md linguist-generated` and `kept.py linguist-vendored=false`
- **THEN** the index stores chunks of `main.py`, `reference.md` and `kept.py`, and none of `vocab.tiktoken`

#### Scenario: One git call for all files
- **WHEN** `collect_files` walks a work tree that holds three indexable files
- **THEN** the indexer starts one `git check-attr -z --stdin linguist-vendored`, whose standard input holds the three paths

#### Scenario: A directory with no repository
- **WHEN** `collect_files` walks a directory that no git work tree holds
- **THEN** it starts no `git check-attr`, and it keeps all the files that the other rules keep

### Requirement: An embedding error holds the HTTP status of the reply
An `EmbeddingsError` from a failed request SHALL hold in `status` the HTTP status of the reply, when each endpoint that was asked gave that status. A request with no reply, or endpoints that gave different statuses, SHALL give no status.

#### Scenario: A gateway reply
- **WHEN** the gateway answers an embedding request with HTTP 400, 404, 413, 422 or 503
- **THEN** the error holds that status

#### Scenario: Two Ollama nodes
- **WHEN** one Ollama node answers HTTP 413, and the other node answers HTTP 404 or does not answer
- **THEN** the error holds no status

### Requirement: A transient batch failure gets one more attempt
An embedding batch that fails with a transient error (a timeout, a connect error, a 429 or a 5xx reply) SHALL get one more attempt after a jittered wait through the clock seam.

#### Scenario: The retry succeeds
- **WHEN** the embedder fails the batch of `file_b.py` once with a transient error, and answers the second attempt
- **THEN** the run returns with all three files indexed

### Requirement: A run stops when the embedding endpoint is not available
A pybreaker circuit breaker of the run SHALL count the batches in a row that fail each attempt with a transient error. The run SHALL stop when the count gets to 3, or when such a batch comes before any batch of the run got vectors. Before it stops, it SHALL mark the files of that batch incomplete. It SHALL raise `EmbeddingsError` with exit status 1, the last error and each file of the skipped batches. It SHALL send no request for the later batches.

#### Scenario: The endpoint fails the first batch
- **WHEN** the run indexes three files with one chunk in each batch, and the embedder fails each request with a 504 reply, a 429 reply or a timeout
- **THEN** the run sends the batch of `file_a.py` twice and waits once. It stores no point, and raises `EmbeddingsError` with exit status 1 that names `file_a.py` and the error

#### Scenario: Three batches in a row fail
- **WHEN** the run indexes six files with one chunk in each batch, the embedder embeds the batch of `file_a.py`, and it fails each later batch with a 504 reply
- **THEN** the run sends no request for `file_e.py` and `file_f.py`. It raises `EmbeddingsError` with exit status 1 that names `file_b.py`, `file_c.py` and `file_d.py`, and the index holds `file_a.py`

### Requirement: An answered batch sets the count of failed batches to 0
A batch that gets vectors SHALL set the count of failed batches in a row back to 0. A batch whose input the endpoint refuses SHALL also set it back to 0.

#### Scenario: An answered batch sets the count back to 0
- **WHEN** the run indexes seven files with one chunk in each batch, the batches of `file_b.py`, `file_c.py`, `file_e.py` and `file_f.py` fail each try, and the embedder embeds or refuses the batch of `file_d.py`
- **THEN** the run sends the batch of `file_g.py`, and the index holds it

### Requirement: A run with a skipped batch exits at the end
After it saves the cache and the counts, a run that skipped a batch SHALL raise `EmbeddingsError` with the first error and each file that it did not index. The exit status is 75 when no skipped batch had a refused input, and 1 otherwise. The next run without `--force` SHALL embed those files again.

#### Scenario: The next run embeds the skipped file
- **WHEN** the embedder fails the batch of `file_b.py` on each try, and answers again after that run
- **THEN** a run without `--force` indexes `file_b.py` only

### Requirement: A permanent batch failure ends the run
An embedding batch that fails with a permanent error, such as a refused key (401 or 403), an unserved model (404) or a malformed reply, SHALL end the run at once with `EmbeddingsError`, exit status 1 and the files of the batch, with no retry. A second batch whose input the endpoint refuses before any batch of the run got vectors SHALL also end the run, because the LiteLLM proxy answers an unknown model with HTTP 400.

#### Scenario: The model is not served
- **WHEN** the embedder fails each request with a permanent `EmbeddingsError` of status 401, 403 or 404, or of no status
- **THEN** the run sends one request, and raises `EmbeddingsError` with exit status 1 whose message holds `Failed to embed batch from`

#### Scenario: Two refused batches and no embedded batch
- **WHEN** the embedder refuses each request with HTTP 400
- **THEN** the run sends two requests, stores no point, and raises `EmbeddingsError` with exit status 1 and status 400 whose message names the second batch

### Requirement: Each collection holds a datetime index of indexed_at
`QdrantClient.ensure_collection` SHALL create a payload index for each entry of `CONST_RAG_PAYLOAD_INDEXES` that the payload schema of the collection does not hold, with the schema type of the entry: a tenant `keyword` index on `project_name`, a `keyword` index on `file_path` and on `visibility`, and a `datetime` index on `indexed_at`. It SHALL do this for a new collection and for a collection that exists.

#### Scenario: A new collection
- **WHEN** `ensure_collection("docs", 4)` runs on a store that does not hold `docs`
- **THEN** the client asks for the indexes `project_name` (keyword, tenant), `file_path` (keyword), `visibility` (keyword) and `indexed_at` (datetime), in that order

#### Scenario: A collection with no payload index
- **WHEN** `ensure_collection("docs", 4)` runs on a store whose collection `docs` holds no payload index
- **THEN** the client asks for the same four indexes and does not create the collection again

### Requirement: Each point holds the hash and the chunk count of its file
The indexer SHALL write three keys in the payload of each point. The key `file_hash` holds the content hash of the whole file of the chunk. The key `file_chunks` holds the count of the chunks of that version of the file in the collection. The key `chunker_version` holds the version of the chunker that made the chunk.

#### Scenario: A file of two chunks
- **WHEN** a run embeds a file whose text gives two chunks
- **THEN** each of the two points holds the content hash of the file as `file_hash`, `2` as `file_chunks` and the version of the chunker as `chunker_version`

### Requirement: A cache miss reads the file state of the project from the store
When the cache file does not hold the content hash of a file with a current chunker version, the run SHALL read the file state of its project from the store once. It SHALL use one paged scroll of `file_path`, `file_hash`, `file_chunks` and `chunker_version` of the collection, in pages of 10,000 points. A run whose cache file holds a current state of each file SHALL read nothing from the store. A failed read SHALL stop the run before it embeds a chunk.

#### Scenario: The cache file holds every file
- **WHEN** a second run with the same cache folder indexes a workspace with no change
- **THEN** the run makes no scroll of the file state and embeds no chunk

#### Scenario: The store read fails
- **WHEN** the scroll of the file state raises `QdrantClientError` in a run with a new cache folder
- **THEN** the run raises that error and embeds no chunk

#### Scenario: The size of a page
- **WHEN** a run with a new cache folder indexes a workspace whose files the store already holds
- **THEN** the client records one `scroll_payloads` call with `page_size` 10,000 and the keys `file_path`, `file_hash`, `file_chunks` and `chunker_version`

#### Scenario: A cache file with no version beside a current store
- **WHEN** the cache file holds only the content hash of a file, and the store holds the file with the current chunker version
- **THEN** the run embeds no chunk

### Requirement: A run skips a file that the store holds whole
The run SHALL skip a file whose points all hold its current content hash as `file_hash`, one `chunker_version` that is not older than the version of the chunker, and whose count of points equals `file_chunks`, with no embed and no upsert. A point with no `chunker_version` SHALL count as version 0.

#### Scenario: The store holds every file
- **WHEN** a run with a new cache folder indexes a workspace whose code file and document the store already holds with their current hashes
- **THEN** the run embeds no chunk, upserts no point, and returns `skipped_files` 2 and `total_chunks` 0

#### Scenario: Two releases index one collection
- **WHEN** runs with an earlier and a later chunker version take turns on an unchanged file that the later version indexed
- **THEN** no run embeds a chunk, and the points of the file stay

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

### Requirement: The client reads payload keys page by page
`QdrantClient.scroll_payloads` SHALL read the points of a collection that match a payload filter in pages of `page_size` points, with only the payload keys that the caller names and no vector, and SHALL start each request at the offset that the page before returned. A collection that does not exist SHALL give no payload. A failed request SHALL raise `QdrantClientError` that names the server and holds no URL.

#### Scenario: Five points over pages of two
- **WHEN** a collection holds five points of project `app` and five of another project, and the caller reads `file_path` and `file_hash` of project `app` with `page_size` 2
- **THEN** the read gives the five payloads of project `app`, each with only those two keys where the point holds them

### Requirement: Module-level statements are chunked
The Python chunker SHALL place the module-level statements that follow the preamble into chunks of the configured token size.

#### Scenario: 300 constant lines after the imports
- **WHEN** a Python module has 300 lines of constant assignments after its import block
- **THEN** each of the 300 constant names appears in the text of a chunk

### Requirement: Python source line coverage
The Python chunker SHALL cover at least 0.98 of the lines of the repository's Python source files, and at least 0.95 of the lines of `constants.py` and `defaults.py`.

#### Scenario: Coverage over the repository source
- **WHEN** the chunker chunks every Python file under `src/`
- **THEN** the ratio of covered lines is at least 0.98 overall, and at least 0.95 for `constants.py` and for `defaults.py`

### Requirement: One size unit for the line window
The line-window chunker SHALL measure `ai.rag.chunk_size` and `ai.rag.chunk_overlap` in tokens of the chunker's `count_chunk_tokens`, and the description of `ai.rag.chunk_size` SHALL state that unit.

#### Scenario: A 512-token window
- **WHEN** the chunker chunks a file with `ai.rag.chunk_size` set to 512 and `ai.rag.chunk_overlap` set to 64
- **THEN** every chunk holds at most 512 tokens as `count_chunk_tokens` counts them, and the description of `ai.rag.chunk_size` names tokens

### Requirement: Line-window chunks stay under the embedding token cap
The line-window chunker MUST clamp its window to `CONST_RAG_MAX_CHUNK_TOKENS`, so that no line-window chunk exceeds the 8,192-token cap before the token split step.

#### Scenario: A configured window larger than the cap
- **WHEN** the chunker chunks a file with `ai.rag.chunk_size` set to 16,000 and `ai.rag.chunk_overlap` set to 1,600
- **THEN** no chunk holds more than 8,192 tokens, and the token split step has no chunk to split

### Requirement: The index command holds no knowledge-base option

`devops ai rag index` SHALL hold no `--include-kb` option. The command SHALL index the files of the knowledge base of the tree as files of the tree, like each other file that it collects.

#### Scenario: The removed option

- **WHEN** a user runs `devops ai rag index --include-kb <path>` *(example)*
- **THEN** the command exits 2, names `--include-kb` as an option that it does not hold, and writes no point

### Requirement: The RAG command group holds no knowledge-base index command

`devops ai rag` SHALL hold no `index-kb` command. A knowledge base is indexed from the tree by `devops ai rag index`, so no second command indexes it.

#### Scenario: The removed command

- **WHEN** a user runs `devops ai rag index-kb` *(example)*
- **THEN** the command exits 2, names `index-kb` as a command that it does not hold, and writes no point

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

### Requirement: A run reports one name for each count
`WorkspaceIndexer.index_workspace` SHALL return a mapping with the keys `indexed_files`, `total_chunks`, `removed_files` and `skipped_files`, and no other key, on the first run and on each later run.

#### Scenario: The keys of two runs
- **WHEN** a workspace is indexed twice with the same indexer
- **THEN** each result holds exactly those four keys

### Requirement: The index command stores the visibility that GitHub reports
`devops ai rag index <path>` SHALL ask GitHub for the visibility of a git checkout only when its origin is on a GitHub host. The GitHub hosts are `github.com`, `www.github.com` and `ssh.github.com`. The command SHALL compare a host in lower case, with one trailing dot removed. It SHALL store `public` for a public repository, and `private` for each other answer and for a failed read of GitHub.

#### Scenario: The answers of GitHub
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `owner/closed` on `github.com`, and `gh api repos/owner/closed` answers `public`, `private`, `internal`, a failed call, or text that is no JSON
- **THEN** the points hold `visibility` `public`, `private`, `private`, `private` and `private`, and the only `gh` call is `api repos/owner/closed`

#### Scenario: Each host name of GitHub
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `https://www.github.com/o/n`, `https://github.com./o/n`, `git@github.com.:o/n.git`, `git@ssh.github.com:o/n.git` or `ssh://git@ssh.github.com:443/o/n.git`, and `gh api repos/o/n` answers `public` or `private`
- **THEN** the points hold that visibility, the only `gh` call is `api repos/o/n`, and the command starts no `ssh`

### Requirement: An SSH origin on another host is resolved with ssh -G
An origin is in SSH form when it is an scp-style remote (`user@host:path`) or a URL whose scheme holds `ssh`. When the host of such an origin is not a GitHub host, the command SHALL run `ssh -G -- <host>` with a limit of 5 seconds, and SHALL read the real host from the `hostname` line of the output. `ssh -G` reads the SSH configuration of the user and uses no network. A GitHub host SHALL ask GitHub. Another host SHALL make the origin foreign.

#### Scenario: An alias that names GitHub
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `git@gh-work:acme/closed.git` or `ssh://git@gh-work/acme/closed.git`, `ssh -G -- gh-work` prints `hostname github.com`, `hostname ssh.github.com` or `hostname GitHub.com.`, and `gh api repos/acme/closed` answers `private`
- **THEN** the points hold `visibility` `private`, the only `ssh` call is `-G -- gh-work`, and the only `gh` call is `api repos/acme/closed`

#### Scenario: An alias that names another host
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `git@gh-work:acme/closed.git`, and `ssh -G -- gh-work` prints `hostname git.example.com`
- **THEN** the points hold `visibility` `public`, and the run makes no `gh` call

#### Scenario: An origin with no SSH form has no alias
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `https://gh-work/acme/closed.git`, `http://gh-work/acme/closed.git`, `git://gh-work/acme/closed.git` or a path of the file system such as `../closed`
- **THEN** the run starts no `ssh`, makes no `gh` call, and the points hold `visibility` `public`

### Requirement: ssh runs only for a plain host name
The command SHALL run `ssh -G` only for a host that matches `[A-Za-z0-9][A-Za-z0-9._:-]*`, and SHALL put the host after `--`. So a host name from an origin never becomes an option of `ssh`, and it never reaches a `Match exec` line of the SSH configuration of the user.

#### Scenario: A host that is no plain host name
- **WHEN** `devops ai rag index` runs on a checkout whose origin is in SSH form and has a host that starts with a dash, holds a space, a control character or shell syntax, or is empty
- **THEN** the run starts no `ssh` and makes no `gh` call, the points hold `visibility` `private`, and the output holds a warning that says that the host is no plain host name

### Requirement: An SSH host that ssh -G cannot resolve stores private
When `ssh -G` cannot name the real host of an origin in SSH form, the command SHALL store `private`, SHALL ask GitHub nothing and SHALL print a warning that names the cause. The causes are: `ssh -G` exits with a status other than 0 (a missing `ssh` gives status 127), `ssh -G` runs longer than 5 seconds, and the output holds no `hostname` line with a value.

#### Scenario: ssh -G cannot answer
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `git@gh-work:acme/closed.git`, and `ssh -G -- gh-work` exits with status 255, is not found, runs longer than 5 seconds, or prints no `hostname` line
- **THEN** the points hold `visibility` `private`, the run makes no `gh` call, and the output holds a warning that names the cause

### Requirement: The index command asks GitHub nothing when it has no repository to ask
A failed git call inside a path that holds a `.git` entry SHALL store `private`. Three kinds of path SHALL store `public`: a path with no `.git` entry, a checkout with no origin, and a checkout whose origin is foreign. An origin is foreign when its host is not a GitHub host, after `ssh -G` resolved the host of an origin in SSH form. The command SHALL ask GitHub nothing for them.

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

### Requirement: A host that only looks like GitHub is foreign
A host name that only holds a GitHub name SHALL be foreign. Examples are `github.com.example.com` and `notgithub.com`. The user part of an origin, as in `github.com@example.com`, SHALL NOT count as the host.

#### Scenario: A host that only looks like GitHub
- **WHEN** `devops ai rag index` runs on a checkout whose origin is `https://github.com.example.com/o/n.git`, `https://notgithub.com/o/n.git` or `https://github.com@example.com/o/n.git`, and GitHub holds a private repository `o/n`
- **THEN** the points hold `visibility` `public`, and the run makes no `gh` call

### Requirement: A private stamp on a name with no slash prints a warning
`devops ai rag index` SHALL print a warning when it stores `private` for a project name that holds no slash. The project name is the value of `--project`, or the name of the indexed folder when the command has no `--project`. The warning SHALL name the project, say that no task repository has that name, say that no search reads those points, and say to give the repository with `--project owner/name`.

#### Scenario: A private project with a bare name
- **WHEN** `devops ai rag index` stores `private` for the project `closed`
- **THEN** the output holds a warning that names `closed`, says that no task repository has that name, and says that no search reads its points

#### Scenario: A private project with no project option
- **WHEN** `devops ai rag index` stores `private` for the folder `closed`, and the command has no `--project`
- **THEN** the output holds a warning that names `closed`

#### Scenario: A private project with an owner and a name
- **WHEN** `devops ai rag index` stores `private` for the project `owner/closed`
- **THEN** the output holds no such warning

### Requirement: The symbol chunker gives one chunk for each joined line range
The symbol chunker of a file that a tree-sitter grammar parses SHALL join the line ranges of the symbols that share a line, and SHALL give one chunk for each joined range. The text of the chunk SHALL be the lines of that range, and its `symbol_names` SHALL hold the name of each symbol of that range in the order of the parser. No two of these chunks SHALL share a line. Two ranges on lines that follow each other SHALL stay apart.

#### Scenario: Two functions on one line
- **WHEN** a test chunks a JavaScript source with two function symbols on the same line
- **THEN** the chunker gives one chunk for that line range, and its `symbol_names` hold both function names

#### Scenario: One function on each of two lines
- **WHEN** a test chunks a JavaScript source with one function symbol on one line and one on the next line
- **THEN** the chunker gives one chunk for each line, and each chunk holds the name of its one function

#### Scenario: A nested function inside an outer function
- **WHEN** a test chunks a JavaScript source with an outer function on lines 1 to 6 and a nested function on lines 2 to 4
- **THEN** the chunker gives one chunk for lines 1 to 6, its `symbol_names` hold both function names, and no chunk holds lines 2 to 4 alone

### Requirement: No two chunks of a file share an id
The chunker SHALL give each chunk of a file an id that no other chunk of that file has. It SHALL give each part of the text of a joined line range in one chunk only.

#### Scenario: JavaScript file with 100 functions on one line
- **WHEN** a test chunks a JavaScript file with 100 functions on one line
- **THEN** no two chunks have the same id, and no two chunks have both the same text and the same line range

#### Scenario: A nested function and an over-limit outer function
- **WHEN** a test chunks a JavaScript file whose outer function holds a nested function and has lines longer than the token limit, so the outer chunk splits
- **THEN** no two chunks have the same id, and no two chunks have both the same text and the same line range

#### Scenario: Two functions that meet on one over-limit line
- **WHEN** a test chunks a JavaScript file in which one function ends and the next one starts on a line longer than the token limit
- **THEN** no two chunks have the same id, and no two chunks have both the same text and the same line range

### Requirement: Each piece of an over-limit chunk has its own id
When the chunker splits a chunk whose text is longer than the token limit, it SHALL give each piece an id of its own, also when two pieces hold the same line range because one line is longer than the limit.

#### Scenario: One long line that holds a symbol
- **WHEN** a test chunks a file whose one line is longer than the token limit and holds a symbol
- **THEN** the chunker gives more than one piece, and no two pieces have the same id

### Requirement: The store holds every chunk of a file whose symbols share a line
After a run indexes a file whose symbols share a line, the store SHALL hold one point for each chunk of that file, so that a second run with no cache file counts the file complete and embeds no chunk.

#### Scenario: A JavaScript file whose functions share a line, indexed twice
- **WHEN** a test indexes a JavaScript file with 100 functions on one line, or with two functions that meet on one over-limit line, two times against the same store, each run with an empty cache folder
- **THEN** the store holds one point for each chunk of the file, and the second run embeds no chunk and reports the file as skipped

### Requirement: The repository marks the built UI bundle as vendored
The repository SHALL mark the built UI files `src/devops_cli/roadmap/project_review/assets/ui/*.js` as `linguist-vendored` in `.gitattributes`, so that `devops ai rag index` leaves them out of the index.

#### Scenario: The attribute of the UI bundle
- **WHEN** `git check-attr linguist-vendored -- src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` runs in a clone of the repository
- **THEN** git prints `set` for that file

#### Scenario: A run skips the UI bundle
- **WHEN** `devops ai rag index` walks a work tree whose `.gitattributes` sets `linguist-vendored` on `assets/ui/*.js`
- **THEN** the run stores no chunk of a file that matches `assets/ui/*.js`

### Requirement: The symbol chunker indexes lines outside symbols
The symbol chunker of a file that a tree-sitter grammar parses SHALL add a chunk for each contiguous span of lines that no symbol chunk and no preamble chunk covers, and SHALL split that span with the token-bounded line window that the Python chunker uses.

#### Scenario: Shell top-level line is indexed
- **WHEN** a test chunks a shell fixture with a function and a top-level `kubectl` line after the function
- **THEN** the chunks hold one chunk that contains the `kubectl` line

### Requirement: Preamble lines stay in one chunk
When the symbol chunker makes a module preamble chunk, the uncovered-span pass SHALL skip the lines of that preamble, so each preamble line appears in exactly one chunk and no two chunks of the file share an id.

#### Scenario: Shell file with a preamble and a function
- **WHEN** a test chunks a shell fixture with four or more lines before the first symbol and a function after them
- **THEN** each preamble line lies in exactly one chunk, and every chunk of the file has an id that no other chunk of the file has

### Requirement: Shell line coverage
The symbol chunker SHALL place each non-empty line of a shell file in at least one chunk.

#### Scenario: Shell fixture has uncovered lines
- **WHEN** a test chunks a shell fixture with functions and non-empty lines outside the functions
- **THEN** each non-empty line of the shell fixture lies in at least one chunk

### Requirement: JavaScript line coverage
The symbol chunker SHALL place each non-empty line of a JavaScript file in at least one chunk.

#### Scenario: JavaScript fixture has uncovered lines
- **WHEN** a test chunks a JavaScript fixture with classes or functions and non-empty lines outside them
- **THEN** each non-empty line of the JavaScript fixture lies in at least one chunk

### Requirement: TypeScript line coverage
The symbol chunker SHALL place each non-empty line of a TypeScript file in at least one chunk.

#### Scenario: TypeScript fixture has uncovered lines
- **WHEN** a test chunks a TypeScript fixture with classes or functions and non-empty lines outside them
- **THEN** each non-empty line of the TypeScript fixture lies in at least one chunk

### Requirement: OpenTofu line coverage
The symbol chunker SHALL place each non-empty line of an OpenTofu file in at least one chunk.

#### Scenario: OpenTofu fixture has uncovered lines
- **WHEN** a test chunks an OpenTofu fixture with blocks and non-empty lines outside the blocks
- **THEN** each non-empty line of the OpenTofu fixture lies in at least one chunk

### Requirement: Covered files keep their chunks
For a file whose non-empty lines all lie in symbol chunks or in the preamble chunk, the symbol chunker SHALL return only those symbol and preamble chunks, with no chunk for an uncovered span and no duplicate chunk id.

#### Scenario: Fully covered file keeps its chunks
- **WHEN** a test chunks a JavaScript file whose non-empty lines all lie inside its function symbols
- **THEN** the chunker returns one chunk for each symbol range with the text of that range, no other chunk, and each chunk id is unique

### Requirement: Blank or closing-bracket spans make no chunk
An uncovered span whose lines are blank, or whose non-empty lines hold only the closing brackets `)`, `]` or `}` with optional trailing `;` or `,`, SHALL make no chunk.

#### Scenario: Blank or closing-bracket span is skipped
- **WHEN** a test chunks a file with an uncovered span of blank lines or an uncovered span that holds only closing brackets
- **THEN** the chunker adds no chunk for that span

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

### Requirement: The new points of a file are stored before its old points are deleted
A run SHALL delete the old points of a file only after it stored all the new points of that file. The delete SHALL keep each point whose id is in the new set of the file, so a chunk with the id of an old chunk stays.

#### Scenario: A search after each write
- **WHEN** a run replaces the points of a file in two batches, and a search follows each upsert and each delete
- **THEN** the store gets the two upserts before the one delete, and each search finds the file

#### Scenario: A delete with named points
- **WHEN** a caller deletes the points of `a.py` with `keep_ids` that names one of its two points
- **THEN** the collection holds that point and the points of the other files

### Requirement: The chunks of a fixed sample belong to one chunker version
A test SHALL hold a fixed sample with a text for each path of the chunker: Python, YAML, Markdown, other documents, plain text, a text over the token limit, and each grammar of the symbol chunker. It SHALL fail when the digest of the chunks of a sample is not the digest that is recorded for the version of the chunker, and when a grammar has no sample.

#### Scenario: The chunks change and the version does not
- **WHEN** a change gives other chunks of a sample and `SemanticChunker.version` stays
- **THEN** the test fails and names the sample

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

### Requirement: Markdown line coverage
Each line of a Markdown file that is not blank SHALL be in a chunk. The text before the first heading SHALL get line-window chunks with no section path. When that text holds no letter and no digit, it SHALL go into the chunk of the first heading.

#### Scenario: Text before the first heading
- **WHEN** a test chunks a Markdown file with a sentence, a comment and a badge, or front matter before its first heading
- **THEN** the first chunk holds that text with its lines, and the section of the heading has its own chunk

#### Scenario: A long text before the first heading
- **WHEN** the text before the first heading is over the size of a chunk
- **THEN** the chunker splits it into windows that hold each of its lines

#### Scenario: The opening rule of short front matter
- **WHEN** a file starts with `---`, two fields, `---` and a heading
- **THEN** the first chunk holds the two rules and the two fields, and no chunk holds only `---`

#### Scenario: A file that starts with a heading
- **WHEN** a test chunks a Markdown file whose first line with text is a heading
- **THEN** the file has one chunk for each section and no other chunk

### Requirement: Each piece of an over-limit chunk keeps the fields of the chunk
When the chunker splits a chunk whose text is longer than the token limit, each piece SHALL hold the fields of that chunk, such as its section path, its symbol names and its metadata. Only the id, the lines, the text and the hash of the text SHALL be its own.

#### Scenario: A Markdown section over the token limit
- **WHEN** a test chunks a Markdown file with a section over the token limit below the heading `Guide`
- **THEN** each piece of that section holds the same section path, which starts with `Guide`, and the pieces together hold the text of the section

#### Scenario: A new version that changes only a section path
- **WHEN** the store holds the pieces of a section with no section path, and a run with a later chunker version indexes the unchanged file
- **THEN** the run embeds no text, and each point of the section holds its section path

### Requirement: Each group of at most 200 batches is one trace
`WorkspaceIndexer._upsert_chunks` SHALL write the spans of at most 200 `ai.rag.upsert_chunk_batch` batches inside one `ai.rag.upsert_chunk_batch_group` span. Each group span SHALL start a new trace and hold one link to the span that was active before the group.

#### Scenario: More batches than one group holds
- **WHEN** a test calls `_upsert_chunks` for 201 chunks with an embedder of batch size 1 inside a `trace_span("ai.rag.index_workspace")` and reads the `otlp` collector
- **THEN** no exported trace holds more than 200 `ai.rag.upsert_chunk_batch` spans, the two `ai.rag.upsert_chunk_batch_group` spans are in two different traces, and the second group span is the root of its trace with one link to the `ai.rag.index_workspace` span

#### Scenario: One group of 200 batches
- **WHEN** a test calls `_upsert_chunks` for 200 chunks with an embedder of batch size 1 inside a `trace_span("ai.rag.index_workspace")` and reads the `otlp` collector
- **THEN** one `ai.rag.upsert_chunk_batch_group` span is the root of a new trace with one link to the `ai.rag.index_workspace` span, and all 200 `ai.rag.upsert_chunk_batch` spans are in that trace

#### Scenario: Three repositories in one pass
- **WHEN** a test indexes 150 batches three times inside one command span and reads the `otlp` collector
- **THEN** the batch spans are in three traces with 150 `ai.rag.upsert_chunk_batch` spans each

### Requirement: Each batch keeps its spans and attributes
Each batch of a group SHALL keep its `ai.rag.upsert_chunk_batch` span with the attributes `rag.collection_name`, `rag.batch_chunks_count`, `rag.batch_index` and `rag.total_chunks`, and the `ai.rag.embed_texts` span and the `qdrant.upsert_points` span that the batch writes SHALL keep their names and attributes.

#### Scenario: The spans of two batches
- **WHEN** a test calls `_upsert_chunks` for two batches with an indexer whose qdrant is a `QdrantClient` over the native client in the in-memory mode and whose embedder is an `EmbeddingsEngine` answered by the gateway fake, and reads the `otlp` collector
- **THEN** the trace of `ai.rag.upsert_chunk_batch_group` holds two `ai.rag.upsert_chunk_batch` spans with `rag.batch_index` 0 and 1, two `qdrant.upsert_points` spans and two `ai.rag.embed_texts` spans, and each span holds its existing attribute keys and values
