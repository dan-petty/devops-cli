# Design

## Decisions

- Read `GET /repos/{repo}/git/trees/{commit}?recursive=1` and compare the object ID of each rendered file with `sha1("blob <length>\0<bytes>")`, which is the object ID that git gives the file.
- A link, a folder or a submodule at a template path has another object ID, so it counts as a file that the repository holds, as before.
- A tree that GitHub cuts (`truncated`) does not prove that a path is absent, so row 9 asks for each path that the tree does not name.
- A branch with no commit holds no file, so row 9 sends no tree read for it.
- GitHub answers 404 to the tree read of a commit that holds no file. Row 9 treats that answer as a cut tree and asks for each path.

## Rejected alternatives

- Run the plans of the repositories at the same time: one request ledger serializes them.
- Raise only `review_timeout_seconds` (dan-petty/homelab#1721): it lets the review end, and each window still spends the requests.
