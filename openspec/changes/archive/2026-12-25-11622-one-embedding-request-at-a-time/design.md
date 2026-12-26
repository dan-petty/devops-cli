# Design

## Decisions

- **A variable for the whole mapping, not for one key.** The keys of `ai.gateway_concurrency` are free text, so a variable name cannot hold each of them. `service.github_app.installation_ids`, `service.api.tokens` and `roadmap.decisions` read a JSON object in the same way. The four now use one function for it.
- **The value stays in the template, not in ConfigMap `devops-cli-config`.** Each job of the stack loads that ConfigMap. Only the ingest sends hundreds of batches, so the other jobs keep the default of 4.
- **The check reads the declarations.** It takes the variables that `devops config env` lists and the other names of each credential. It has no list of exceptions. The one variable that the code read without a declaration gets one.
