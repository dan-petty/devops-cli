# Design

## Decisions

- **The scan reports and the last step gates.** The scan keeps `--severity HIGH,CRITICAL` and its SARIF, so code scanning lists each HIGH finding. It exits 0. The gate step runs with `--severity CRITICAL` and the `exit-code` input. This is the lowest change that keeps the HIGH alerts.
- **The gate follows the upload.** The upload step runs on `!cancelled()`. With the gate as the last step, code scanning holds the analysis of the category also when the gate fails.
- **The gate reads the cache.** It passes `--skip-db-update` and the same cache directory as the print step, so it needs no second pull of the database and no second read of the layers.
- **The ignore entries of #10294 go.** They hid HIGH findings that no longer fail a job. Leaving them would hide the findings from code scanning and from the log.
- **#10305 stays.** It asks for the bump of `gh`, `helm` and `kubectl`. Without the entries, it is a normal item and the alerts are the reminder.
- **Report-only jobs stay as they are.** Their `exit-code: "0"` makes the gate step pass.

## Rejected alternatives

- **Scan once with `--severity CRITICAL`.** It drops the HIGH findings from the SARIF, so code scanning loses its alerts.
- **Keep the HIGH gate and add more ignore entries.** Each new release of Go or of a library adds entries, and each entry expires in 3 days.
- **Change the Trivy flags of each workflow.** The action is the one place that sets them (`ci-image-scan`).
