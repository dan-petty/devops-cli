# Design

## Decisions

- **Fix the child environment, not the fallback.** kubectl in a pod failed because it got no address of the API server. With the two keys it uses the ServiceAccount, applies its defaults and names the cause of an error, so the fallback stays as it is.
- **Pass the keys where kubectl runs.** `_run_cmd` runs the kubectl and helm commands of `devops k8s`, and the `--follow` read and the LogQL fallback call `run_subprocess` themselves. All three pass `CONST_K8S_IN_CLUSTER_API_SERVER_ENV`. The default allowlist of `run_subprocess` stays the same, so no other child gets the keys.
- **One constant for the keys.** `src/devops_cli/tf/env.py` and the kubectl callers read the same constant.
- **The native error goes to the debug log.** The fallback replaces it with the error of kubectl. kubectl reads the pod object first: a missing pod gives `NotFound`, and a pod whose logs the ServiceAccount cannot read gives `Forbidden`. The log keeps the class and the HTTP status of the cause. It keeps no response text, because the response of the API server can echo request data.

## Rejected alternatives

- **Report the native error and run no kubectl** (the first head of the change). Reviews O and P showed that a pod with two containers and no `--container`, and a call with no `--namespace`, then fail on a workstation.
- **Copy the defaults of kubectl into the native read.** This makes a second copy of the default container and of the namespace rules, which kubectl already has.
- **Add the keys to the default allowlist.** Each child of the CLI would get them; only Kubernetes clients need them.
