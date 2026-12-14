# Design

## Decisions

- Without `--watch`, the list does not catch the error of the read. The wrapper of `new_typer()` reports a `DevOpsCLIError`, such as the `ArgoError` of a refused token, and the command exits with its code. CONTRIBUTING.md says that a command raises the error and does not report it.
- With `--watch`, a failed refresh shows the error in place of the table, and the watch goes on. A watch is a live view for a person, and the next refresh can pass, for example after `devops k8s sync-secrets` stores a new token or after Argo CD starts again. `argo cd applications get --watch` also shows the error of a refresh and goes on.
- The view of a failed refresh is one `Text` line in the style `status.error`, with the prefix `✗` of `print_error`. It is not a row of the table, so the table holds only data. `Text` does not parse markup, so a reply of Argo CD that holds Rich markup shows as text.
- The watch view catches `DevOpsCLIError`, `httpx2.HTTPError` and `ValueError`. These are the errors of the settings, the token, the request, the transport and the JSON of the reply. Any other error stops the watch with its report.
- A watch that a person stops with Ctrl+C exits 0, also after a failed refresh. This is the behavior of `get --watch` and of `LiveResourceWatcher`.
- `LiveResourceWatcher` uses `get_console()` when the caller gives no console. The fix is at the watcher, so each `--watch` command gets the role styles, not only the list.

## Rejected alternatives

- **End the watch at the first failed refresh.** A short network fault would stop a long watch, and the person must start it again.
- **Keep the error row in the watch view.** The issue asks for a table that holds only data, and the row put the error text inside Rich markup.
- **Exit non-zero after Ctrl+C when the last refresh failed.** A person stops a watch, and no script reads the exit status of a watch that a person stopped.
- **Push the theme on the console in the list command.** Each other caller of `LiveResourceWatcher` has the same fault, so the fix belongs in the watcher.
