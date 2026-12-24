# Tasks

## 1. Start the agent under a subreaper

- [x] 1.1 Add `test_the_implement_agent_starts_under_a_subreaper` to `tests/k8s/test_k8s_cluster_job.py`. It fails on the command `devops`
- [x] 1.2 Set `command: [tini, -s, --, devops]` on the container of the template `agent`
- [x] 1.3 Name the case of an Argo Workflow in the row `DevopsPodProcessesNearLimit` of `docs/CLUSTER.md`

## 2. Prove the option

- [x] 2.1 Run 100 `git commit` commands in a probe pod of the runner image under a PID 1 with the wait loop of `argoexec`. Result: 99 zombies without `tini`, 0 with `tini -s`
