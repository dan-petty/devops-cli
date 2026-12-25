# Design

## Decisions

- **A last line, not an exit code.** The texts come from a command substitution with a pipe to `tr`, so the exit code of git is lost. A last line that the shell prints only after each `git log` exited 0 gets through the pipe and needs no temporary file. On a full disk, a temporary file stays empty, as after a scan with no finding (#11574).
- **`git cat-file tag` stays outside the group.** It fails for each ref that is no annotated tag, which is the usual push.
- **The scan still runs on the shorter text.** If the part that git gave names the domain, the hook prints that place. If not, it says that its scan failed.
