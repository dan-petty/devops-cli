# Tasks

## 1. Hook

- [x] 1.1 Run the hook `gitleaks-domain` also at the stage `pre-push`, and scan the added lines of the pushed commits. The command makes a commit that no hook scans. It fails on the base, because the hook does not run at that stage.
  - Verification: `$ export GITLEAKS_DOMAIN_CONFIG=../d.toml; pc=$(uv run which pre-commit) && t=$(mktemp -d) && printf '[[rules]]\nid="d"\nregex="example\\\\.org"\n' > $t/d.toml && git init -q -b main $t/r && cp .pre-commit-config.yaml $t/r/ && cd $t/r && git add . && git commit -qm base && git update-ref refs/remotes/origin/main main && echo example.org > a.txt && git add . && git commit -qm leak && ! "$pc" run gitleaks-domain --hook-stage pre-push --from-ref main~1 --to-ref main > ../out && grep -q '^File: *a.txt' ../out && ! grep -q 'example.org' ../out`
- [x] 1.2 Scan the commit messages, the names of the added files, the resolution of a merge, the name of the ref and the message of a tag. The commit of the command changes no file.
  - Verification: `$ export GITLEAKS_DOMAIN_CONFIG=../d.toml; pc=$(uv run which pre-commit) && t=$(mktemp -d) && printf '[[rules]]\nid="d"\nregex="example\\\\.org"\n' > $t/d.toml && git init -q -b main $t/r && cp .pre-commit-config.yaml $t/r/ && cd $t/r && git add . && git commit -qm base && git update-ref refs/remotes/origin/main main && git commit -q --allow-empty -m 'see example.org' && ! "$pc" run gitleaks-domain --hook-stage pre-push --from-ref main~1 --to-ref main > ../out && grep -q '^Place: *message of commit' ../out && ! grep -q 'example.org' ../out`
- [x] 1.3 Take the 5 s of the new hook from the limit of `zizmor`, so that the total of the push limits stays the same.
  - Verification: `$ uv run pytest -q tests/invariants/test_workflow_contracts.py -k pre_push`

## 2. Documents

- [x] 2.1 Name the scan of a push in `docs/SDLC.md`, `CONTRIBUTING.md` and rule 8 of `SECURITY.md`.
  - Verification: `$ uv run devops docs check`
