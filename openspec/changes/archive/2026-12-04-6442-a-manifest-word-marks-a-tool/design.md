# Design

## Decisions

- **Match the deployed text on a structured reference of the tool**: `Inventory.uses` reads three
  forms: the full `owner/name` of the tool at a token boundary in any case, a package install line
  that names the tool, and an exact entry of the tool list. The manifest key `resources.limits` and
  the word `github` name no tool. The base read
  `any(_whole_word(name).search(self.deployed) for name in tool_names(url))` at
  `src/devops_cli/roadmap/inventory.py:347`, and it gave `in-use` to `limits` and to
  `semantic-release/github`.
- **Read the tool list of the deployed source modules into the new `tools` field of the inventory**:
  the three source modules of `DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS` name the programs in
  string constants, such as `BIN_OPA: str = "opa"` at `src/devops_cli/config/commands.py:42` and
  `_devtools("jq", "test:live"),` at `src/devops_cli/roadmap/runner_tools.py:136`. `_read_files` at
  `src/devops_cli/roadmap/inventory.py:202` reads their text, and the change parses each of them with
  `ast`: the string constant of a module-level assignment to an upper-case name and the string
  argument of a call are entries. A docstring and a dict key are no entry, so the word `github` of the
  docstring of `commands.py` and the key `"vale"` of `runner_tools.py` name no tool.
- **Keep the two references that the issue asks for**: the full `owner/name` counts anywhere in the
  deployed text, so the `image:` value `image: ghcr.io/berriai/litellm:main` and the workflow line
  `uses: semantic-release/github@v6` both count, and a package install line such as
  `RUN apt-get install -y --no-install-recommends jq` counts the program `jq`.
- **Keep the census scenario and its fixture**: #7157 re-recorded the fixture with structured
  reference lines at `3a671b50b`, and the owner set the floor of 40 of the 40 target tools before
  this change. The replay of the base measured 40 of the 58 tools in use over the deployed paths and
  34 of the 58 with no deployed reference, so the earlier floor of 55 could not hold.
- **Leave the verdict logic alone**: `src/devops_cli/roadmap/alternatives.py` turns a `covers` or
  `partly` reply into `in-use` from the inventory. The false `in-use` comes from the inventory, and
  #6347 already updated `_verdict_of` for standard library tools.

## Rejected alternatives

- **The whole-word match of `_whole_word`**: it gave `in-use` to `limits` from `resources.limits` and
  to `semantic-release/github` from the word `github`. Evidence: the reproduction on the base gives
  `limits True`, `requests True` and `github True`, and `git grep -i -w -F limits -- k8s .devcontainer`
  gives 33 lines of 18 files.
- **Parse every deployed file as YAML**: a `.tf` file, a `Dockerfile` and a templated YAML file are no
  YAML. Evidence: the deployed paths of the clone hold no `.tf` file, and `k8s` holds 16 `image:` lines
  beside a `Dockerfile` of `.devcontainer`.
- **Count a quoted string literal of every deployed file**:
  `k8s/devops/dashboards/project-metrics.json:1219` holds `"github",` and
  `k8s/devops/dashboards/ai-spend.json:857` holds `"legendFormat": "requests",`, so the two false hits
  stay. The entries come from the source modules alone.
- **Lower the floor of 55 in this change**: AGENTS.md rule 5 lets only the owner lower a threshold, and
  the replay gave 34 of the 58 tools in use. #7157 re-recorded the fixture and the owner set the floor
  of 40.
- **Change the verdict logic of `alternatives.py`**: #6347 already changed `_verdict_of`, and the false
  `in-use` comes from the inventory alone, so a second change of the same lines mixes two concerns.
