# Design

## Decisions

- **The guard reads the plan with no pipe.** In a pipe, `grep` can stop at the first match before `printf` writes all of a long plan. With `pipefail`, the SIGPIPE status of `printf` then reads as no match. GNU grep 3.12 reads its whole input when its output is /dev/null, but ugrep does not. A here-string gives `grep` the whole plan as a file. The guard stops only on grep status 1, so a grep error (status 2) also stops the commands. The commands run in bash or zsh, because `sh` has no here-string.
- **The stop advice plans first.** `--rotate` replaces each differing key of the selected Secrets, also a key that adopts, such as `DEVOPS_CLI_MCP_TOKEN`. A plan shows each such key before the person replaces it.
- **The advice names the context of the push.** `PushPlan` gets the context of the options, as the restart commands already do. A copy of the advice then reaches the same cluster.

## Rejected alternatives

- **Keep the pipe and turn off `pipefail` in the guard.** Then a failure of `printf` is hidden too, and the guard still depends on how `grep` reads its input.
- **Name only the token keys in the advice.** `push-secrets` has no option that selects one key, so the advice cannot limit a replace to the token keys.
