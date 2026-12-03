# Tasks

## 1. Behavior: replace a key in one run

- [x] 1.1 In `tests/commands/k8s/test_bootstrap_roadmap_key.py`, write tests on a gateway of the test that refuses a second key with the same alias, as LiteLLM does: `--force` replaces the key while a key holds the alias; the request to `/key/generate` holds no alias; the first delete request comes after the apply of the Secret and the restart; `--force` replaces a live Secret that differs from the keyring; a failed delete names the step and the state and sends no later request; a second run after a failed run leaves one key under the alias; a first run with no stored key gives the key the alias
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py` fails before the change
- [x] 1.2 In `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`, mint with no alias, store the key, push with `PushOptions(rotate=True)`, delete each key of the alias and the key that the keyring held, give the new key the alias, and name the step and the state in the error of a step that fails after the mint
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py`

## 2. Behavior: a stored key gets the model names of the Service

- [ ] 2.1 In `tests/commands/k8s/test_bootstrap_roadmap_key.py`, write tests of a run with a stored key and no `--force`: a new model name of the Service configuration goes to the key with `POST /key/update` after the names that the key holds, and the key value stays; `--models` gives the names; a key that holds each name gets no update; a key with an empty list gets no update; a key that the gateway does not hold ends the run with an error that names `--force`; the dry run prints the names and the steps and sends no request
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py` fails before the change
- [ ] 2.2 In `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`, read the names of the stored key with `GET /key/info`, add each name that it does not hold with `POST /key/update`, and print the steps in the dry run
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py`

## 3. Behavior: the message of a live value that differs

- [ ] 3.1 In `tests/commands/k8s/test_bootstrap_roadmap_key.py`, write a test of a run with a stored key against a live Secret that differs: the message names `devops k8s push-secrets --only devops/roadmap-service-llm-key --rotate` and `devops k8s bootstrap-roadmap-key --force`. In `tests/k8s/test_cluster_secret_push.py`, compare the full sentence of the message of `push-secrets`
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py tests/k8s/test_cluster_secret_push.py` fails before the change
- [ ] 3.2 In `src/devops_cli/k8s/secret_push.py`, add `PushOptions.differs_hint` with the text of `push-secrets` as its default, and print it in `describe_problems`. In `roadmap_key_bootstrap.py`, give the sentence of the key command
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py tests/k8s/test_cluster_secret_push.py`
- [ ] 3.3 Regenerate the command reference
  - Verification: `$ uv run devops docs generate --check`

## 4. Documents

- [ ] 4.1 In `k8s/README.md`, correct the `devops/roadmap-service-llm-key` bullet: the run with a stored key adds the model names of the Service configuration and keeps the key value, `--models` with a stored key, the dry run, and the rotation with `--force` in one run
  - Verification: `$ ! grep -n 'delete the old key on the gateway and then run' k8s/README.md`

## Workflow follow-up

- Pending a person: run `devops k8s bootstrap-roadmap-key` on the live cluster to give the key of the Service the model names of its configuration (dan-petty/homelab#722). Only a person changes a key on the live gateway.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
