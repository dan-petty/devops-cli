# Proposal

## Why

Issue #9619. `install_collections` (`src/devops_cli/infra/plan.py:489`) installs the pinned collections of an infra repository with `ansible-galaxy collection install`, and that install runs in the container `agent` of an `infra-plan` or an `infra-apply` runner Job (#9286 gives those rows their phases). ADR 0061 keeps the GitHub credential out of `agent`, because `agent` runs repository code. A `type: git` requirement of a private remote therefore cannot install there, and no record states which collection sources the runner supports. The error of a failed install names neither ADR 0061 nor a source that works, and a git prompt that waits ends the install on the 600 s timeout with no message. The live `infra.repos` list is empty (`src/devops_cli/config/settings.py:2917-2920`), so no repository is affected now, and the decision is needed before an operator onboards a repository that pins such a collection.

## What Changes

- `install_collections` starts `ansible-galaxy` with `GIT_TERMINAL_PROMPT=0`, so git cannot wait on a credential prompt. `install_requirements` takes an optional environment and merges it over the environment of the repo's `ansible.cfg`, and the target folder stays the collections path. `devops infra onboard` passes no environment, so the install of a person keeps its prompt.
- `install_collections` raises `InfraReadError` that names the identifier of each Git requirement, ADR 0061 and the collection sources that need no credential (`type: galaxy`, `type: file`, `type: dir`, `type: subdirs` and `type: url`) when the install fails or times out and the requirements file holds a Git requirement. A failed install of a file with no `type: git` requirement keeps its error.
- A timeout of the install becomes an `InfraReadError` of the domain. Today `subprocess.TimeoutExpired` leaves `install_collections` and the CLI boundary reports it as an unexpected error.
- `git_collection_names` in `src/devops_cli/infra/repo_content.py` gives the identifier of each Git requirement of the top-level `collections:` list of a requirements file. A Git requirement is a mapping with `type: git` (its `name`, else its `source`), a mapping with no `type` whose `name` starts with `git+` or `git@`, or a plain string entry that starts with `git+` or `git@`. `ansible-galaxy` resolves the last two forms to `git` too, so a private remote in them needs the same message.
- The `infra-plan` spec gains requirements for the supported collection sources, the environment of the install, the message of a failed `type: git` install, and the classifier of the requirements file. The install is the one behavior that the plan and the apply share (`src/devops_cli/infra/apply.py:548` calls the same function), and `infra-plan` already owns it in "The plan runs the playbook in check mode".
- The change alters the environment of a child process and an error message, which a consumer observes, so it has a spec delta. It changes no command, option or manifest.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `infra-plan`: ADDED requirements for the supported collection sources, the environment of the collection install, the message of a failed `type: git` install and the classifier of the requirements file. No existing requirement changes, so the active change #9286, which MODIFIES "The plan runs the playbook in check mode", and this change touch no common requirement.

## Impact

- Code: `src/devops_cli/infra/plan.py`, `src/devops_cli/infra/ansible_facts.py`, `src/devops_cli/infra/repo_content.py`, `src/devops_cli/lang/en/errors.py`.
- Tests: `tests/infra/test_plan.py`, `tests/infra/test_ansible_facts.py`, `tests/infra/test_onboard.py`, new `tests/infra/test_git_collection_names.py`.
- Documents: none. No hand-written document states the collection sources, and `devops docs generate` rewrites no page because no command and no option changes. `docs/ERRORS.md` lists the exception class and its code, not each message, and the change adds no exception class.
- Dependencies: none. `GIT_TERMINAL_PROMPT` is already an accepted override of `build_subprocess_env` (`CONST_GIT_NONINTERACTIVE_ENV` in `src/devops_cli/config/constants.py:1297`).

## Feasibility

Read at the branch base, and with the tools of this checkout on 2026-12-13:

- The install passes no git key today. `install_requirements` runs `ansible-galaxy` with `env=config_env(project) | {"ANSIBLE_COLLECTIONS_PATH": str(target)}` (`src/devops_cli/infra/ansible_facts.py:186`). A probe of `install_collections` on a project whose `collections/requirements.yml` holds one `type: git` requirement, with a doubled `run_subprocess` that exits 1, prints `MESSAGE: ansible-galaxy collection install stopped with exit code 1: fatal: could not read Username` and `ENV KEYS: ['ANSIBLE_COLLECTIONS_PATH']`. The message names neither ADR 0061 nor a supported source, and the environment holds no `GIT_TERMINAL_PROMPT`.
- A timeout is not a domain error. The same probe with a doubled `run_subprocess` that raises `subprocess.TimeoutExpired` prints `RAISED: TimeoutExpired | domain error: subprocess`. The runner lets the error out (`src/devops_cli/core/process.py:1053-1056`: `proc` is None when the run raised a timeout), and the CLI boundary maps it to `UNEXPECTED_ERROR`.
- `GIT_TERMINAL_PROMPT=0` reaches git. `ansible-galaxy` 2.22.1 clones a `type: git` collection with `subprocess.check_call([git, 'clone', ...])` and no environment of its own (`/usr/lib/python3/dist-packages/ansible/galaxy/collection/concrete_artifact_manager.py:458`), so git inherits the environment of `ansible-galaxy`. The manual of git 2.55.0 states: `GIT_TERMINAL_PROMPT`: "If this Boolean environment variable is set to false, git will not prompt on the terminal (e.g., when asking for HTTP authentication)." (`zcat /usr/share/man/man1/git.1.gz | grep -A 4 GIT_TERMINAL_PROMPT`).
- The collection sources are a closed set of six values. `Requirement.from_requirement_dict` accepts `file`, `galaxy`, `git`, `url`, `dir` and `subdirs` and refuses any other (`/usr/lib/python3/dist-packages/ansible/galaxy/dependency_resolution/dataclasses.py:437`).
- A requirement with no `type` can be a Git requirement. `Requirement.from_requirement_dict` sets `req_type = 'git'` when `type` is absent and the `name` starts with `git+` or `git@` (`/usr/lib/python3/dist-packages/ansible/galaxy/dependency_resolution/dataclasses.py:165-166`, `:400-402`), and a plain string entry becomes `{'name': <string>}` (`/usr/lib/python3/dist-packages/ansible/cli/galaxy.py:839-842`). A probe of `from_requirement_dict({'name': 'git+https://example.com/org/priv.git', 'version': 'main'}, ...)` prints type `git`. A `source` with no `type` is no Git requirement: the flag `_ALLOW_CONCRETE_POINTER_IN_SOURCE` is `False` (`dataclasses.py:42`), and a probe of a `source`-only entry ends with an error that names no clone.
- A bare list is no collection requirements file. `ansible-galaxy collection install -r` parses the file with `allow_old_format=False` (`/usr/lib/python3/dist-packages/ansible/cli/galaxy.py:974-978`), and a probe of `ansible-galaxy collection install -r requirements.yml -p ./target` on a bare list prints `[ERROR]: Expecting requirements file to be a dict with the key 'collections' that contains a list of collections to install` (ansible-core 2.22.1). Only the mapping with a top-level `collections:` list can install a collection.
- The install reaches `agent` through the phases. CronJob `devops-cli-runner` runs the init containers `prepare` and `agent` and the container `publish` (`k8s/devops/cronjob-runner.yaml:58`, `:146`, `:234`), and `build_job` adds `--phase <phase> --work <folder>` to each container (`src/devops_cli/k8s/cluster_job.py:292-295`). `devops roadmap step infra-plan` takes no `--phase` today (`src/devops_cli/commands/roadmap_step_infra_plan.py:14-26`), so the phased path starts when #9286 lands. This change needs no part of #9286: `install_collections` runs today from `run_plan` (`src/devops_cli/infra/plan.py:652`) and from `apply_saved_plan` (`src/devops_cli/infra/apply.py:548`), and the tests double the process edge, so they prove the behavior offline.
- `infra.repos` is empty by default (`src/devops_cli/config/settings.py:2917-2920`), so no repository is affected now.

The premise holds. No compensating code is needed.

## Existing Tool Considered

`ansible-core` provides `ansible-galaxy`, the open and maintained installer that `install_requirements` already runs (`/usr/bin/ansible-galaxy`, core 2.22.1). The alternatives check of 2026-12-12 gives the verdict `none` and names no other tool. The change builds no replacement for `ansible-galaxy` and adds no dependency: it sets one environment key that git documents, reads the requirements file with the `yaml` parser that `repo_content.py` already imports, and adds one message.

Cost: about 20 lines of classifier, about 15 lines of message and error handling, one optional parameter, and 18 tests in four files (9 classifier tests, 6 plan tests, 2 `install_requirements` tests and 1 onboard test): one agent run, about 2 hours. The change deletes no internal code: the environment, the message and the classifier are new, and the generic `read_failed` error stays for the installs that hold no `type: git` requirement.
