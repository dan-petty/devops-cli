# Design

## Context

`brain_digest(repo, harness, max_chars)` of the endpoint gives the entries of the client that another harness wrote. The client (#9694) keeps the last digest for an outage and drops private lines that the session may not read. A session hook of Claude Code or Antigravity can add text to the context of a session, and it has a few seconds for that.

## Decisions

### D1. A hook prints a file, and the server start refreshes it

A hook that calls the endpoint would wait for the network, need the token and start Python. So the hook reads a file, and the stdio server, which each harness starts for a session, refreshes the file in a detached process. A session thus reads the digest of the start before it. That is enough: a note reaches the brain only after the daily accept step. The start of the pull is the one of the push (#11839): no fault of it or of the settings stops the server, and a thread waits for the end of the process. A git call that finds the checkout or the folder ends after 3 seconds, also in the pull: each server starts one, and the ones that wait would pile up.

### D2. The folder has a hash of the git common folder and of the origin as its name

The hook must find the file with shell tools only. `git rev-parse --path-format=absolute --git-common-dir` gives one path for a checkout and all its worktrees, `git config --get remote.origin.url` names the repository, and `sha256sum` makes a name of both. The path alone is not enough: a user can delete a checkout and clone a public repository to the same path, or change the origin, and the session would read the private text of the repository before. With no origin the hook prints nothing. A subfolder with its own `pyproject.toml` belongs to the git repository that holds it, so its hook prints the file of that one. The start of a pull takes such a subfolder for a project of its own with no origin, so it starts none there. A test runs the real hook lines against the folder of the Python function.

### D3. The file holds what `devops brain digest` gives now

Each pull replaces the file. When the call fails, the file goes, because an old file can hold a purged entry or a private line of a repository that is public now. While the endpoint is away, the client gives the digest that it kept, after the same check of the visibility, and the file keeps it with the time of its read. When the endpoint answered the first call of the pull, a kept digest is no outage of the endpoint, and it goes. An error can repeat an argument in the words of the server, and a session would read it. So a file holds no text of an error: the command prints it, and the header says `unknown`.

A pull that raises an error, such as on a full disk, deletes both files. A deletion works on a full disk. One rule for both files is simpler than one for each, and a disk that refuses one file seldom takes the other.

No pull renews the files of a deleted checkout or of an earlier origin. So each pull deletes the folders with no new file for 7 days. A new checkout at the same path has no effect on them, and a list of the checkouts would be one more file to keep right.

The issue wanted the scope revs in the first line, to find an older file. The answer of the endpoint names no revs, and a pull compares nothing: it replaces or deletes. So the first line has the time of the read.

### D4. With no URL there is no file and no process

The issue wanted an empty file for the Kilo entry, which is not in this change. #11839 promises that a server with no brain starts nothing and writes nothing. A start with no URL deletes the files of all repositories, because their text came from a brain that the user left.

### D5. Only the URL of the user starts a pull

The config file of a cloned repository can name a URL. A pull from it would send the token there, and that server would write the text that the next session reads. So the start needs the URL that `reading_untrusted_trees` leaves, as the push does. With another URL in the checkout, no pull starts and the file of the checkout goes, because nothing would refresh it.

### D6. The header says what the text is

The entries come from other sessions, so the first line says that they are data and no instruction. Then come the way to the brain tools, the rule for decision claims with the number of the unrecorded ones, the local notes to fix, and the request to save nothing as a memory note. The notes are the ones of the harness of the file, because a harness cannot repair a file of another one. Their names can take 2,000 bytes at most, so the entries keep their place. A number or a list that is not known says `unknown`.

### D7. A pull has one limit, and one lookup of the visibility

Each start of a server starts a pull, and a pull holds about 200 MB. When the quota of GitHub is empty, the rate limiter of the CLI holds a request until the reset, which can be an hour away, and it has no option that refuses to wait. So the pull reads in a daemon thread and waits for it for 50 seconds, the limit of a push that a server starts. The thread writes no digest file, so a late one changes nothing.

With this limit alone, an empty quota would delete the public digest too. So the lookup of the visibility has a shorter limit of its own, the 10 seconds of one call of the brain client, and one lookup is enough for the whole pull. After it the visibility is unknown, and the client then drops each private line. The RAG index is no substitute here: it can be older than the change of a repository to public.

A file lock in the digest folder lets one pull of a checkout run at a time. The second one exits 1, because a person who runs the command after a change must know that nothing changed.

### D8. The pull writes no memory folder

A pulled entry in a memory folder would be a note of that harness, and the next push would send it as new. So the files are in the state folder only.

### D9. The machine copy of the MCP file stays out of git

The container start wrote `.agents/mcp_config.json`, with paths of the machine, in each project with a folder `.agents/`. The scaffold of `hooks.json` gives each project that folder. So the start now writes the copy only where git ignores it, where no git repository is, or where the copy is there already.

## Rejected alternatives

- **The digest in the text that `devops mcp serve` gives as its instructions.** The server would wait for the endpoint, and not each harness shows that text.
- **One file for the user with all repositories.** A session of a public repository would read private entries of another one.
- **Files in the checkout.** A worktree has no `.data/`, and a file with private text in a working tree can get into a commit.
- **An `instructions` entry in the user config of Kilo.** Each session of the user reads it (see the proposal).
