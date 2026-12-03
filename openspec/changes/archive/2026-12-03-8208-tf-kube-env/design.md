# Design

## Decisions

- Pass a variable only for a root that needs it. The kube settings follow `backend "kubernetes"`, and the token follows `tf/github`. SECURITY.md keeps the rule that ambient credentials stay out of a child.
- Omit `KUBE_CTX` when no context is found. The backend then uses the current context itself. `converge` still stops, because its reach check needs a context.
- A file that python-hcl2 cannot parse counts as not declaring the backend, with a debug log. OpenTofu reports the real error, as it did before the change.
- With several paths in `KUBECONFIG`, the context probe runs with no `--kubeconfig`: kubectl reads `KUBECONFIG` itself.
- Never pass `KUBE_TOKEN` or `KUBE_HOST`: a credential does not pass from the environment.

## Rejected alternatives

- Add `KUBE_CONFIG_PATH`, `KUBE_CTX` and `GITHUB_TOKEN` to the generic allowlist. It reaches every command, not only `devops tf`.
- A second copy of the converge helper in the commands. One helper serves both.
