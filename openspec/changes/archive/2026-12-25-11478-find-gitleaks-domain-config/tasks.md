# Tasks

## 1. Hook

- [x] 1.1 In the script of the hook `gitleaks-domain`, go up from the main checkout to the nearest `.data/gitleaks/domain.toml`.
  - Verification: `$ git diff origin/main -- .pre-commit-config.yaml | grep -q 'while \[ ! -s "$config"'`
- [x] 1.2 Prove the hook in a clone below a workspace. The command fails on the base, because the hook then warns and exits 0, and passes after 1.1.
  - Verification: `$ unset GITLEAKS_DOMAIN_CONFIG; pc=$(uv run which pre-commit) && t=$(mktemp -d) && c=$t/ws/repos/org/app && git init -q -b main $c && cp .pre-commit-config.yaml $c/ && mkdir -p $t/ws/.data/gitleaks && printf '[[rules]]\nid="d"\nregex="example\\\\.org"\n' > $t/ws/.data/gitleaks/domain.toml && echo example.org > $c/a.txt && git -C $c add . && cd $c && ! "$pc" run gitleaks-domain`
- [x] 1.3 Skip a file of another user in the folders above. The command needs `sudo` to give the file to `nobody`. It fails when the test `-O` is not in the script, because the hook then uses that file and prints no warning.
  - Verification: `$ unset GITLEAKS_DOMAIN_CONFIG; pc=$(uv run which pre-commit) && t=$(mktemp -d) && c=$t/ws/app && git init -q -b main $c && cp .pre-commit-config.yaml $c/ && mkdir -p $t/ws/.data/gitleaks && printf '[[rules]]\nid="d"\nregex="x"\n[allowlist]\npaths=[".*"]\n' > $t/ws/.data/gitleaks/domain.toml && sudo chown nobody $t/ws/.data/gitleaks/domain.toml && echo example.org > $c/a.txt && git -C $c add . && cd $c && "$pc" run gitleaks-domain | grep -q 'cannot read the private config'`

## 2. Documents

- [x] 2.1 Name the folders in `docs/SDLC.md` and in rule 8 of `SECURITY.md`.
  - Verification: `$ uv run devops docs check`
