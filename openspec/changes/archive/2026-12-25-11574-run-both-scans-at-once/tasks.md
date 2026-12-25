# Tasks

## 1. Hook

- [x] 1.1 Run the scan of the diffs in the background, wait for it, and set the limit to 8 s. The command gives a stand-in for gitleaks that takes 3 s for each scan. It fails on the base, because two scans in a row need 6 s.
  - Verification: `$ pc=$(uv run which pre-commit) && t=$(mktemp -d) && mkdir $t/bin && printf '#!/bin/sh\nsleep 3\ncase " $* " in *" stdin "*) cat >/dev/null; echo "[]";; esac\n' > $t/bin/gitleaks && chmod +x $t/bin/gitleaks && echo x > $t/d.toml && export GITLEAKS_DOMAIN_CONFIG=$t/d.toml PATH=$t/bin:$PATH && git init -q -b main $t/r && cp .pre-commit-config.yaml $t/r/ && cd $t/r && git add . && git commit -qm base && git update-ref refs/remotes/origin/main main && echo y > a.txt && git add . && git commit -qm more && timeout 5.5 "$pc" run gitleaks-domain --hook-stage pre-push --from-ref main~1 --to-ref main`
- [x] 1.2 Refuse the push when the scan in the background fails.
  - Verification: `$ pc=$(uv run which pre-commit) && t=$(mktemp -d) && mkdir $t/bin && printf '#!/bin/sh\ncase " $* " in *" stdin "*) cat >/dev/null; echo "[]";; *) sleep 1; exit 1;; esac\n' > $t/bin/gitleaks && chmod +x $t/bin/gitleaks && echo x > $t/d.toml && export GITLEAKS_DOMAIN_CONFIG=$t/d.toml PATH=$t/bin:$PATH && git init -q -b main $t/r && cp .pre-commit-config.yaml $t/r/ && cd $t/r && git add . && git commit -qm base && git update-ref refs/remotes/origin/main main && echo y > a.txt && git add . && git commit -qm more && ! "$pc" run gitleaks-domain --hook-stage pre-push --from-ref main~1 --to-ref main > ../out && grep -q 'its scan failed' ../out`
- [x] 1.3 Keep the total of the push limits below the limit of the agent shell.
  - Verification: `$ uv run pytest -q tests/invariants/test_workflow_contracts.py -k pre_push`
