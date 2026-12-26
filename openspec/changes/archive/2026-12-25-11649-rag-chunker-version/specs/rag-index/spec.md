## MODIFIED Requirements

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
The run SHALL embed a file whose points hold no `file_hash`, another hash, an older `chunker_version`, more than one version, or fewer points than `file_chunks`. It SHALL delete the points of a stored file that the workspace no longer holds, and of a file that gives no chunk.

#### Scenario: One file changed
- **WHEN** a run with a new cache folder indexes a workspace of two files, one of them edited since the store got it
- **THEN** the run embeds only the chunks of the edited file, and the store holds only the new points of that file

#### Scenario: Points with no file hash
- **WHEN** a run with a new cache folder indexes a workspace whose points hold no `file_hash`, and then a second run with a new cache folder indexes it again
- **THEN** the first run embeds each file once, and the second embeds no chunk

#### Scenario: A file that a skipped batch left incomplete
- **WHEN** a run skipped a batch inside `big.py`, and a run with a new cache folder resumes
- **THEN** the resume embeds every chunk of `big.py` and no chunk of the other file

#### Scenario: A file deleted from the workspace
- **WHEN** a run with a new cache folder indexes a workspace that no longer holds a file whose points the store holds
- **THEN** the run deletes the points of that file and returns `removed_files` 1

#### Scenario: A file that became empty
- **WHEN** a file of two indexed files is now blank and a run indexes the workspace
- **THEN** the store holds no point of that file, and the points of the other file stay

## ADDED Requirements

### Requirement: A new chunker version indexes an unchanged file again
When the version of the chunker is later than the version of the stored points of a file, a run without `--force` SHALL chunk and embed the file again. Points of a release that wrote no version SHALL be embedded once. A run that stops before the last file SHALL leave the stored files current, so the next run embeds only the other files.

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
