# Design

## Decisions
- The key is a hash of the checkout path, the commit, the changed files, the release and the folder of the running package. The issue names the commit and the release. The digest reads the files of the checkout, so an edit of a pin or of a setting would stay hidden until the next commit. `git status` names the changed files, and the size and the time of each tell one edit from the next.
- With no answer from `git status`, the search builds the digest and keeps nothing, because a kept digest could hide an edit.
- The search reads the key again after a build. A checkout that moved during the build gives a digest of two states, and that digest is not kept.
- The kept file carries the content hash of the digest. The search compares it with the hash of the sections that it read, so a cut or edited file is built again.
- The folder keeps the 32 newest files. Each commit and each edit adds one.
- The process keeps one digest in its memory. A long MCP process would otherwise keep one for each commit.
- The files have the mode 0600. A checkout can hold edits that are not public.

## Rejected alternatives
- A key of the commit and the release only, as the issue proposes. An agent that edits a setting and then searches would read the old one.
- No kept digest for a checkout with changed files. An agent works in such a checkout most of the time, so most searches would still build.
- A faster build. The introspection of the commands and the symbols of all modules take most of the time, and each search would still pay for them.
