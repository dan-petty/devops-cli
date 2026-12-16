# Tasks

## 1. Hook

- [x] 1.1 In the script of the hook `gitleaks-domain` in `.pre-commit-config.yaml`, use `.data/gitleaks/domain.toml` of the main checkout when `GITLEAKS_DOMAIN_CONFIG` is unset and the checkout has no non-empty own file.
  - Verification: `$ git diff origin/main -- .pre-commit-config.yaml | grep -q git-common-dir`
- [x] 1.2 Prove the hook in a linked worktree. The command fails on the base, because the hook then warns and exits 0, and passes after 1.1.
  - Verification: `$ pc=$(uv run which pre-commit) && t=$(mktemp -d) && git init -q -b main $t/m && cp .pre-commit-config.yaml $t/m/ && git -C $t/m add . && git -C $t/m -c user.name=t -c user.email=t@example.com commit -qm i && mkdir -p $t/m/.data/gitleaks && printf '[[rules]]\nid="d"\nregex="example\\\\.org"\n' > $t/m/.data/gitleaks/domain.toml && git -C $t/m worktree add -q $t/w -b o && echo example.org > $t/w/a.txt && git -C $t/w add a.txt && cd $t/w && ! "$pc" run gitleaks-domain`

## 2. Documents

- [x] 2.1 Add the requirement to `openspec/specs/ci-gitleaks/spec.md` through the change delta, and check the documents.
  - Verification: `$ uv run devops docs check && openspec validate 10295-gitleaks-domain-config-in-worktree --strict`
