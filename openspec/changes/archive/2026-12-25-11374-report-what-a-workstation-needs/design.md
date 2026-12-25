# Design

## Decisions

- **`warn` is a gap that is unknown, or that a service may not need.** A locked keyring hides the credentials and the token of `gh`, so both rows give `warn` and name `devops devcontainer unlock-keyring`. A service that can answer with no credential, such as Qdrant, also gives `warn`. Only `fail` changes the exit code.
- **A start makes four of the six checks.** The keyring is locked until a person opens a terminal, and a sign-in needs the network. The line at the start would then be wrong or late.
- **Claude Code names the options that have no value.** `claude plugin configure <plugin> --json` holds the names, so the CLI reads no internal file of Claude Code. The answer also holds the values that are no secret. No row shows a value.
- **The fixes are lines below the table.** In a terminal of 80 columns, a table with a column for the fix cut a long command or put a line break in it, so a person could not copy it.
- **`claude` does not start before its first run.** That run writes its state file, and the doctor writes no file. With no state file, no plugin is installed, so the row fails with the install command.
- **A list in the settings gives a key for each item.** A path in the first item of `infra.repos` has the evidence `infra.repos[0].path`, and the fix names `infra.repos`.
- **The folders of `data` do not count.** The CLI makes them at the first write.
- **minikube needs no sign-in.** It is a cluster of the workstation, and `post-start` starts it.

## Rejected alternatives

- **The manifest and the stored options of a plugin.** Rejected: the plan of #11374 reads both files, because no source showed that `claude plugin configure` exists. Claude Code 2.1.347 has the command, and the place of a secret option is no public interface.
- **A fix option.** Rejected: #11374 asks for a command that only reads.
- **`pre-commit run`.** Rejected: hooks can change files.

## Risks / Trade-offs

- `devops` keeps the request budget of GitHub in its cache folder, so `gh auth status` can change that cache file. The command changes no file of the workspace, the settings or the home folder's configuration.
- An older Claude Code has no `plugin configure`. The Plugins row then gives `warn`.
