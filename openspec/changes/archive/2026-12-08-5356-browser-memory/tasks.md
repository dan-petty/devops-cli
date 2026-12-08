# Tasks

## 1. Measure 4-client browser memory and clean up

Kind: measurement.

- [x] 1.1 Run 4 concurrent Playwright `1.65.3` clients across 9 public pages at 1280 px and 400 px for 10 minutes, poll `kubectl top pod`, query Prometheus, and delete the temporary Job
  - Verification: `$ kubectl -n devops get jobs` shows no benchmark Job remaining
- [x] 1.2 Verify `deployment/browser` memory limit (`4Gi`) meets the `>= 1.25x` peak rule (`2257Mi`) and post the measurement record on `#5356`
  - Verification: `$ kubectl -n research get deploy browser -o jsonpath='{.spec.template.spec.containers[0].resources.limits.memory}'` prints `4Gi`

## 2. Document measured peak in CLUSTER.md

Kind: documents.

- [x] 2.1 Replace the unmeasured sentence in bullet `The limits` of `docs/CLUSTER.md` with the measured peak, date, release, and limit rule
  - Verification: `$ rg -n 'Peak memory with 4 clients' docs/CLUSTER.md` prints one match and `$ rg -n 'No one has measured the memory of 4 clients' docs/CLUSTER.md` prints none
