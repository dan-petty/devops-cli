# Design

## Decisions

- **A field on the entry, not a list of keys.** `SecretEntry.adopt` keeps the rule next to the source of the key. The two token keys set it; each other key keeps the default.
- **Keep the live value, and store no copy.** With an empty keyring entry, the push applies the live value of a token key unchanged (`_kept` in `src/devops_cli/k8s/secret_push.py`). Server-side apply then changes nothing, and `SecretPlan.changed` sees no change, so no pod restarts. The keyring stays empty, so a later push never spreads an old admin token to other places.
- **The kept state has its own plan label.** `would keep` tells that the live value stays and that the keyring has no copy. The warning names the empty keyring entry and the command that stores a token. With no live value, the key keeps the state `would skip`.
- **A kept value goes back byte for byte.** `_decode` reads bytes that are not UTF-8 as lone surrogates, so `_encode` uses `surrogateescape` too. Else a kept value that is not text would stop the push with `UnicodeEncodeError`.
- **The README commands stop on a `would keep` or an `unchanged` of the Argo CD token without `rotate=--rotate`.** Else the commands make a token, write it over the keyring value and stop at the push on `differs`.
- **The Grafana advice plans first.** `--rotate` replaces each differing key of the Secret, so a revoked Argo CD token in the keyring could replace the live one. The README runs `--plan --rotate` first, and pushes only when the Grafana token key is the only `would rotate`.
- **The dry run names the kept value.** `_placeholder` names the live value as the second source of a key that never adopts, as `_kept` does.
- **A differing token key gets its own advice.** A delete of its keyring entry keeps the live value and adopts nothing. So the stop names `devops k8s push-secrets --only <secret> --rotate` for keyring values that work, and tells what a delete does. The keyring value can be a token that a later run revoked. A differing key that adopts keeps the advice of the caller.
- **The dry run follows the plan.** A key that never adopts and has no generator never writes its keyring entry, so the dry run lists no such write.
- **The README commands name the step that stopped them.** Each cause has its own advice:
  - A plan stop needs a fix of the cause. When only `DEVOPS_CLI_ARGOCD_TOKEN` differs, `rotate=--rotate` makes a new token and replaces the live value.
  - A push stop needs `rotate=--rotate`.
  - A stop at the last step names the other tokens that stayed.
- **The guard reads the whole plan.** With `-q`, `grep` can stop before `printf` writes all of a long plan. With `pipefail`, the SIGPIPE status of `printf` then reads as no match, and the guard lets the plan through. The guard sends the output of `grep` to /dev/null instead.

## Rejected alternatives

- **Leave the key out, and let server-side apply remove the live value.** The first version of this change built this. Each review round found another path where it removed a token that works. Review AD (issuecomment-7685349085) found that the README push gate and the `deploy-stack` gate did not stop on `would remove`. It also found that `deploy-stack` pushes `devops` too (`_push_stacks_for` in `src/devops_cli/k8s/stack_lifecycle.py`). Review AC (issuecomment-7685387403) found `removed` on Secrets that the push never applies, because `_write` applies only a Secret with data. The owner chose the kept value on 2026-12-14.
- **A `kubectl patch` command that removes each old key.** The token commands of k8s/README.md already replace an old token with `rotate=--rotate`, and a patch would be a second way to do that step.
- **Turn adoption off for each optional key.** Other optional keys, such as the client keys of `devops/devops-cli`, adopt by design.
