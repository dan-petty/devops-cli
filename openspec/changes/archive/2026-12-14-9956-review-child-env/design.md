# Design

## Decisions

- Give the review child the environment of the parent (`isolate_env=False`). The child is devops-cli itself, and it needs the GitHub App key, the model key and the store keys, as the parent does. This is the form of the other child devops processes that need the settings of the parent.

## Rejected alternatives

- Pass only a minted installation token as `GH_TOKEN`: the child still has no model key and no store keys, and a token lives one hour, which a long review can pass.
- Add the credential names to `extra_allowed_keys`: `build_subprocess_env` drops a denied name before it reads the allowed names, so the App key and the API keys stay out.
- Run the review in the parent process: the review reads the git history of its working directory, so the change would move the clone handling into `review run`, which is a larger change for a P0 fix.
