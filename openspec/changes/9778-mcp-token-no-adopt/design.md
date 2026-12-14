# Design

## Decisions

- **A field on the entry, not a list of keys.** `SecretEntry.adopt` keeps the rule next to the source of the key. The two token keys set it; each other key keeps the default.
- **Leave the key out, and let server-side apply remove it.** The push already treats a key that it owns and no longer writes as a removal, and it restarts the pod. So no `kubectl patch` step is needed after a push older than #9750.
- **The plan tells what happens to the live value.** The push removes a key that it owns alone, as `SecretPlan.changed` counts. It keeps a key that another field manager owns. So an optional key that the push leaves out gets the state `would remove` or `would skip`, and the warning names the case. With no live value, it names only the empty keyring entry.
- **The README commands stop before a removal that they do not intend.** A `would remove` of the Grafana token means that this keyring lacks a token that works. A `would remove` of the Argo CD token without `rotate=--rotate` would make a token and then stop at the push on `differs`.
- **A differing token key gets only the replace advice.** A delete of its keyring entry makes the next push remove the live value. So the stop names `devops k8s push-secrets --only <secret> --rotate` and warns against the delete. The keyring value can be a token that a later run revoked, so the advice applies when the keyring values work. A differing key that adopts keeps the advice of the caller.
- **The dry run follows the plan.** A key that never adopts and has no generator never writes its keyring entry, so the dry run lists no such write.
- **The README commands name the step that stopped them.** Each cause has its own advice:
  - A plan stop needs a fix of the cause. When only `DEVOPS_CLI_ARGOCD_TOKEN` differs, `rotate=--rotate` makes a new token and replaces the live value.
  - A push stop needs `rotate=--rotate`.
  - A stop at the last step names the other tokens that stayed.
- **The guard reads the whole plan.** With `-q`, `grep` can stop before `printf` writes all of a long plan. With `pipefail`, the SIGPIPE status of `printf` then reads as no match, and the guard lets the plan through. The guard sends the output of `grep` to /dev/null instead.

## Rejected alternatives

- **A `kubectl patch` command that removes each old key.** The push removes a value that it wrote, and a patch would be a second way to do the same step.
- **Turn adoption off for each optional key.** Other optional keys, such as the client keys of `devops/devops-cli`, adopt by design.
