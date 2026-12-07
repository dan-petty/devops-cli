# Tasks

## 1. The hook

- [x] 1.1 Add the hook `gitleaks-domain` to `.pre-commit-config.yaml`, after the hook `gitleaks` (`:107-111`), with the definition of the design: the entry `sh -c`, the script that reads `GITLEAKS_DOMAIN_CONFIG` (default `.data/gitleaks/domain.toml`), the warning and exit 0 when that file is absent or empty, and the run `gitleaks git --pre-commit --redact --staged --verbose --config <path>`, with `pass_filenames: false` and `verbose: true`.
  - Verification: `$ uv run --no-sync pre-commit run gitleaks-domain --all-files`
  - The command exits 0 and prints the warning that names `GITLEAKS_DOMAIN_CONFIG` and the path .data/gitleaks/domain.toml, because this clone holds no private config yet. A hook id that the file lacks makes pre-commit exit 1 with `No hook with id`.
- [x] 1.2 Prove the four cases of the hook in a scratch clone. Write the script of this task to `.data/agent/scratch/check-domain.sh`, run it, and remove it. It writes only under `.data/agent/scratch/`.
  - Verification: `$ sh .data/agent/scratch/check-domain.sh`
  - The four lines `case 1` to `case 4` print the exit codes 1, 0, 0 and 0. Case 1 prints `File: b.txt` and `File: tests/a.txt`, and the output of the whole script holds no `example.com`.

```sh
#!/bin/sh
set -u
root=$(git rev-parse --show-toplevel)
work="$root/.data/agent/scratch/domain-hook"
rm -rf "$work"
git clone -q "$root" "$work"
cd "$work" || exit 1
printf '%s\n' "[[rules]]" 'id = "configured-domain"' "regex = 'example\\.com'" > ../domain.toml
printf 'x example.com y\n' > b.txt
mkdir -p tests
printf 'x example.com y\n' > tests/a.txt
git add b.txt tests/a.txt
GITLEAKS_DOMAIN_CONFIG=../domain.toml "$root/.venv/bin/pre-commit" run --config "$root/.pre-commit-config.yaml" gitleaks-domain
echo "case 1 (both paths, redacted) exit=$?"
git rm -q --cached b.txt tests/a.txt
printf 'x example.org y\n' > c.txt
git add c.txt
GITLEAKS_DOMAIN_CONFIG=../domain.toml "$root/.venv/bin/pre-commit" run --config "$root/.pre-commit-config.yaml" gitleaks-domain
echo "case 2 (clean file) exit=$?"
env -u GITLEAKS_DOMAIN_CONFIG "$root/.venv/bin/pre-commit" run --config "$root/.pre-commit-config.yaml" gitleaks-domain
echo "case 3 (no config) exit=$?"
: > ../empty.toml
GITLEAKS_DOMAIN_CONFIG=../empty.toml "$root/.venv/bin/pre-commit" run --config "$root/.pre-commit-config.yaml" gitleaks-domain
echo "case 4 (empty config) exit=$?"
```

- [x] 1.3 Confirm that the runner table holds the programs of the new hook, so no file under `src/` changes.
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/test_roadmap_runner_tools.py`
  - The test passes: `sh` and `gitleaks` are already held for the runner pod (`src/devops_cli/roadmap/runner_tools.py:147`, `:167`).

## 2. The step

- [x] 2.1 Add the step "Run gitleaks on the configured domain in the pull request range" to the job `static` of `.github/workflows/ci.yml`, after the step "Run gitleaks on pull request range" (`:94-100`), with the definition of the design: the condition `if: github.event_name == 'pull_request'`, the timeout, the two SHAs, `GITLEAKS_CONFIG_TOML` from the secret `GITLEAKS_DOMAIN_CONFIG_TOML`, the warning and exit 0 when that variable is empty, and the run `gitleaks git --log-opts="${BASE_SHA}..${HEAD_SHA}" --redact --verbose` with no `--config`.
  - Verification: `$ uv run --no-sync pre-commit run actionlint --hook-stage manual --all-files && uv run --no-sync pre-commit run zizmor --hook-stage manual --all-files`
  - The command exits 0 and reports no finding.
- [x] 2.2 Prove the two cases of the step in a scratch clone. Write the script of this task to `.data/agent/scratch/check-domain-range.sh`, run it, and remove it. It writes only under `.data/agent/scratch/`.
  - Verification: `$ sh .data/agent/scratch/check-domain-range.sh`
  - The line `case 1` prints exit code 1 and the two lines `File: b.txt` and `File: tests/a.txt`. The line `case 2` prints exit code 0 and the warning that names the absent private config. The output holds no `example.com`.

```sh
#!/bin/sh
set -u
root=$(git rev-parse --show-toplevel)
work="$root/.data/agent/scratch/domain-range"
rm -rf "$work"
git clone -q "$root" "$work"
cd "$work" || exit 1
printf '%s\n' "[[rules]]" 'id = "configured-domain"' "regex = 'example\\.com'" > ../domain.toml
git -c user.name=agent -c user.email=agent@example.org commit -q --allow-empty -m base
BASE_SHA=$(git rev-parse HEAD)
mkdir -p tests
printf 'x example.com y\n' > tests/a.txt
printf 'x example.com y\n' > b.txt
git add tests/a.txt b.txt
git -c user.name=agent -c user.email=agent@example.org commit -q -m head
HEAD_SHA=$(git rev-parse HEAD)
run_step() {
  if [ -z "${GITLEAKS_CONFIG_TOML:-}" ]; then
    echo "The private gitleaks config of the configured domain is absent, so the domain check did not run. A fork pull request gets no repository secret."
    return 0
  fi
  gitleaks git --log-opts="${BASE_SHA}..${HEAD_SHA}" --redact --verbose
}
export BASE_SHA HEAD_SHA
GITLEAKS_CONFIG_TOML=$(cat ../domain.toml)
export GITLEAKS_CONFIG_TOML
run_step
echo "case 1 (secret present) exit=$?"
GITLEAKS_CONFIG_TOML=
export GITLEAKS_CONFIG_TOML
run_step
echo "case 2 (secret empty) exit=$?"
```

## 3. The documents and the gate

- [x] 3.1 Replace the sentence of rule 8 of `SECURITY.md` (`:29`) that says no check holds the rule, from `No check holds this rule for the domain of the cluster since #8041` to `a person reviews each change for a domain, a host or an address.`, with this text: "The value of `k8s.domain` and `cloudflare.domain` is in the config and in no file, so no check of the repository reads it from git: the hook `gitleaks-domain` and the step "Run gitleaks on the configured domain in the pull request range" of `ci.yml` read a private gitleaks config that git does not hold. The hook reads the path in `GITLEAKS_DOMAIN_CONFIG`, which defaults to the file .data/gitleaks/domain.toml, and the step reads the repository secret `GITLEAKS_DOMAIN_CONFIG_TOML`. A run with no private config warns and passes, so a pull request from a fork checks no domain. `gitleaks` also scans each commit for secrets, and a person reviews each change for a host or an address." Write the default path in plain prose, with no code span, because `devops docs check` resolves each code-span path against the files that git tracks and the path is gitignored.
  - Verification: `$ uv run --no-sync devops docs check`
  - The command exits 0 and reports no finding.
- [x] 3.2 In `docs/SDLC.md`, remove the node `P2b["domain: no commit names a configured domain"]` from the subgraph `PrePush` of the diagram of Phase 4 (`:167`), because no hook of the stage `pre-push` runs it, and add the node `H9["gitleaks-domain: no commit names the configured domain"]` after `H8[openspec gate]` (`:160`). Add a bullet to the list "Pre-Commit Hardening" (`:193-203`) after the bullet of `detect-private-key`: "- `gitleaks` and `gitleaks-domain`: `gitleaks git` scans the staged changes with `.gitleaks.toml`, and a second run with a private config refuses the configured domain in any path, `tests/` included. A run with no private config warns and passes, and the step "Run gitleaks on the configured domain in the pull request range" of `ci.yml` runs that config from the repository secret over the pull request range."
  - Verification: `$ rg -n 'gitleaks-domain' docs/SDLC.md && ! rg -n 'P2b' docs/SDLC.md`
  - The first command prints the two new lines, and the second finds nothing.
- [x] 3.3 Add one line at the end of `## Status History` of `docs/adr/0032-infrastructure-templates-live-in-four-homes.md` (`:95-100`): "2026-12-06: Fact out of date: Confirmation, the hook `gitleaks-domain` refuses the real domain in devops-cli (#8538)." Use the date of the commit in place of 2026-12-06. Change no other line of the record and leave its `body-hash`, because the body is its text without the section `## Status History` (`docs/adr/README.md:43-51`).
  - Verification: `$ uv run --no-sync pytest -n 0 tests/invariants/test_adr_records.py`
  - The test passes, and `rg -n -C 2 'gitleaks-domain' docs/adr/` prints the new line near `## Status History`.
- [x] 3.4 Confirm that git tracks no private config and no domain.
  - Verification: `$ git check-ignore .data/gitleaks/domain.toml && test -z "$(git ls-files .data/gitleaks)"`
  - The command exits 0: the first part prints the path, because `.gitignore` holds `.data/*`, and the second part finds no tracked file under `.data/gitleaks/`.
- [x] 3.5 Run the gate over the whole tree.
  - Verification: `$ make lint`
  - The command exits 0. It runs the stage `manual`, which includes `openspec validate --all --strict` and holds no new hook, so it needs no private config.

## Workflow follow-up

- Pending a person: store the private gitleaks config as the repository secret `GITLEAKS_DOMAIN_CONFIG_TOML`, and write the same content to the file .data/gitleaks/domain.toml in each checkout, because the file holds the configured domain and a person types each secret value that an agent would see (SECURITY.md, Agent Steps). The config holds a `title` and one `[[rules]]` entry with `id = "configured-domain"` and a `regex` that matches the domain, and it extends no file.
- Pending an agent: after the merge, run `uv run --no-sync pre-commit run gitleaks-domain --all-files` on `origin/main` in a checkout with no private config, and post in one comment on the item that the hook exits 0 and prints the warning that names `GITLEAKS_DOMAIN_CONFIG`, or the output that it printed instead.
