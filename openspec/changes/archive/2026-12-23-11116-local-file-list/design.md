# Design: #11116

The `git ls-files` call of `list_repo_files` gets `CONST_GIT_LOCAL_ONLY_ENV`. The process runner then gives the child no token and starts no lookup.

## Known limit

The limit needs a sparse partial clone that leaves out the `.gitignore` file of a folder that git reads, for example the root file. Git also never fetched the blob of that file. No untracked file is necessary.

`git ls-files` must then fetch the blob. The two keys refuse the fetch, so git exits 128. `list_repo_files` logs a warning and walks the folder. The walk can list files that git ignores, also in the folders that the clone includes.

The change accepts this limit and adds no code for it:

- The base gives the same result when git cannot reach the remote.
- No job of this repository makes a sparse clone. The blobless clones of the roadmap are full checkouts, so they hold each `.gitignore` file.

## Rejected alternatives

- **Make each `git ls-files` child local in the process runner.** Rejected: the caller knows that its call needs no remote, and #10392 gives the caller the means to say so.
- **Fetch the missing blob before the listing.** Rejected: that needs a token again, for a clone that no job makes.
