# AI and RAG Cheatsheet

This cheatsheet describes how to index and search code and documents with the `devops ai rag` commands.

## Managed Repository Ingestion

The command `devops ai rag ingest` indexes all git repositories configured in `service.repos`.

```bash
# Ingest all repositories configured in service.repos
devops ai rag ingest

# Ingest one or more specific repositories
devops ai rag ingest --repo owner/repo-a --repo owner/repo-b

# Simulate ingestion without network calls or changes
devops ai rag ingest --dry-run
```

### Ingestion Behavior

1. **Preconditions**:
   - `qdrant.url` must be set in configuration or environment.
   - `service.repos` must contain at least one repository.
2. **Removed Repositories**:
   - The command removes projects that are no longer in `service.repos` from the Qdrant vector database and deletes their cached trees. A failed delete keeps the cached tree and fails the pass after each configured repository got its turn (exit 75 for a transient cause, 1 otherwise).
3. **Incremental Updates**:
   - The command checks the remote `HEAD` commit using `git ls-remote --symref`.
   - If the remote `HEAD` matches the recorded commit and points are intact, the command skips re-indexing.
   - When a commit changes, the command updates a shallow checkout and indexes changed files.
   - The command finds the changed files with no local cache. Each point in Qdrant holds the content hash of its file (`file_hash`) and the count of the chunks of that file (`file_chunks`). When the local cache does not hold a file, the command reads these keys of the project from Qdrant and skips each file that Qdrant holds whole with its current hash. So a new pod of the `rag-ingest` Workflow embeds only the changed files.
   - Points that a release before `file_hash` wrote hold no file hash. The first run after the update embeds each such file once.
4. **Collection Refill**:
   - If `devops ai rag clear` deletes the collection, the next ingestion pass detects missing points and refills all configured repositories.

> [!WARNING]
> Do not index a local working tree under a managed repository name (`<owner>/<name>`). Use `devops ai rag ingest` for managed remote repositories and use `devops ai rag index` for your local workstation projects.

## Visibility and Search Scoping

All repositories, public and private, share the one collection `devops_rag`. The name is `<qdrant.collection_prefix>_rag`. Each point holds the `visibility` of its repository. The ingestion pass reads the visibility from GitHub and rewrites it when it changes. [RAG access](../../ARCHITECTURE.md#6b-rag-access) gives the design.

A search reads two sets of points and no others:

- **Public points**: the points of public repositories and of local projects that carry `visibility = public`.
- **Task repository points**: the points of the repository of the run, public or private.

The task repository comes from the run (a Service worker or a Job sets it) or from the setting `service.github_app.token_repository`. In a cluster Job, the setting comes from the pinned config file and from the environment, and never from the working copy. On a workstation without a pinned config file, the setting can also come from the project config of the working directory. You cannot pass the task repository as an option, and a model cannot pass it as a tool argument.

- **Search by a person**: `devops ai rag query` and the MCP tool `ai_rag_query` read public points, unless the process has a task repository. A private repository stays hidden, even when `--project` names it.
- **Narrowing**: `--project <owner>/<name>` keeps one project of the points that the search may read. It never adds access.
- **Project brain**: `devops brain search` and the tool `brain_search` read public points. They read the task repository too when a Service worker sets the run scope.
- **Local projects**: `devops ai rag index <path>` asks GitHub for the visibility only when the origin is on a GitHub host: `github.com`, `www.github.com` or `ssh.github.com`. It stores the visibility that GitHub reports. An SSH origin on another host can be an alias of your SSH configuration, so the command runs `ssh -G -- <host>` (no network) to find the real host. A foreign host stores `public` and asks GitHub nothing. When `ssh -G` cannot answer, or a git call fails inside a path that holds a `.git` entry, it stores `private` and prints a warning with the cause. A path with no `.git` entry, or a checkout with no origin, stores `public`. A `private` stamp on a project name with no slash prints a warning that names the project, because no task repository has that name. A search by a person does not read a point with `visibility = private`.
- **Visibility change**: a repository that turns private keeps `visibility = public` on its points until an ingestion pass reaches it. A pass indexes the repositories one after another. Normally the pass reaches the repository within about 4 minutes. A long reindex of an earlier repository, or the backoff of a retry after exit 75, makes the wait longer.
- **Missing index**: when the collection does not exist, a search fails with "RAG index unavailable: run devops ai rag index". An empty result means the index holds no match.

```bash
# Search public points (and the task repository, when the process has one)
devops ai rag query "database connection pool"

# Keep one project of those points
devops ai rag query "database connection pool" --project owner/some-repo
```

The search has no score threshold and no collection option. A fused score has no absolute meaning, so `--top-k` sets the number of results. A second collection for a test uses `qdrant.collection_prefix`.

## Common Commands

| Command | Purpose |
| :--- | :--- |
| `devops ai rag ingest` | Ingest and index all managed repositories from `service.repos`. |
| `devops ai rag ingest --repo <owner>/<name>` | Ingest a single managed repository. |
| `devops ai rag index [path]` | Index a local workspace or directory into the one collection. |
| `devops ai rag query <text>` | Search the points that the access filter allows with a hybrid dense and `content` full-text query. |
| `devops ai rag query <text> --project <name>` | Keep the chunks of one project in the search. |
| `devops ai rag drift` | Detect staleness between files and the vector index. |
| `devops ai rag status` | Show the endpoint, the embedding model and the point count of each Qdrant collection. |
| `devops ai rag clear` | Delete the collection and the local index cache. |
