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
