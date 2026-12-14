# Design

## Decisions

- **A field on the entry, not a list of keys.** `SecretEntry.adopt` keeps the rule next to the source of the key. The two token keys set it; each other key keeps the default.
- **Leave the key out, and let server-side apply remove it.** The push already treats a key that it owns and no longer writes as a removal, and it restarts the pod. So no `kubectl patch` step is needed after a push older than #9750.
- **The skip warning names the cause.** A key with `adopt` false says that the push does not adopt the live value, in place of the text that the live Secret holds no value.
- **The dry run follows the plan.** A key that never adopts and has no generator never writes its keyring entry, so the dry run lists no such write.
- **The README commands name the step that stopped them.** Each cause has its own advice: a plan stop needs a fix of the cause, a push stop needs `rotate=--rotate`, and a stop at the last step names the tokens that stayed.

## Rejected alternatives

- **A `kubectl patch` command that removes each old key.** The push removes a value that it wrote, and a patch would be a second way to do the same step.
- **Turn adoption off for each optional key.** Other optional keys, such as the client keys of `devops/devops-cli`, adopt by design.
