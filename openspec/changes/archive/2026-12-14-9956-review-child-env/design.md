# Design

## Decisions

- Give the review child the environment of the parent (`isolate_env=False`). The child is devops-cli itself. It needs the GitHub App key, the model key and the store keys, as the parent does. The other child devops processes that need the settings of the parent use the same form.

## Rejected alternatives

- Pass only a minted installation token as `GH_TOKEN`: the child still has no model key and no store keys.
- Add the credential names to `extra_allowed_keys`: `build_subprocess_env` drops a denied name before it reads the allowed names. So the App key and the API keys stay out.
- Run the review in the parent process: the child process gives each review its own time limit. A change of that form is too large for a P0 fix.
