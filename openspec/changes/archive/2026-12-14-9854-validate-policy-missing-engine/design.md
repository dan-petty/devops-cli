# Design: Fail k8s validate-policy when the policy engine did not run

## Context

`run_subprocess(cmd, check=False)` returns `returncode=127` when an executable is absent from PATH and returns the engine's non-zero exit status on CLI errors. `validate_k8s_policy` ignored `res.returncode` and parsed stdout into an empty list, yielding `failed_count == 0`.

## Decisions

1. Detect missing engine binaries (`res.returncode == 127`) in `validate_k8s_policy` and raise `KubernetesError` naming the missing executable and stderr message.
2. Detect non-zero engine failures with no parsed rule results (`res.returncode != 0 and not rule_results`) and raise `KubernetesError` with the engine error output.
3. Leave non-zero exits that carry parsed rule results untouched so `validate-policy` renders the policy table and exits 1 as before.
