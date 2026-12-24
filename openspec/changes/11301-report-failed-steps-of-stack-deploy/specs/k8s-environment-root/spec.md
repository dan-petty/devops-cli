# Spec Delta

## MODIFIED Requirements

### Requirement: The teardown deletes the build of the product base in reverse
`devops k8s teardown-stack` SHALL delete the objects of the build of the product base in the reverse order of the applies of `deploy-stack`: first the objects of a chart kind, then the others, each part in reverse. It SHALL warn and skip the objects of a chart kind that `kubectl api-resources` does not list. A dry run SHALL list each object under `details.product_base_deletes`, in the order of the deletes, and SHALL give the error of a failed build under `details.product_base_failure`.

#### Scenario: The teardown of the fixture product base
- **WHEN** a dry run of `devops k8s teardown-stack --stack devops --dry-run --product-dir <fixture>` runs on the fixture product base of the deploy test
- **THEN** the plan lists the objects under `details.product_base_deletes` in the reverse order of `details.product_base` of the deploy dry run

#### Scenario: The teardown of a cluster without the chart of the kind
- **WHEN** the product base holds a CronWorkflow and a ConfigMap, the cluster does not serve the kind `CronWorkflow`, and `devops k8s teardown-stack --stack devops --k8s-dir <tree> --product-dir <product>` runs
- **THEN** the command warns that the cluster does not serve kind `CronWorkflow`, starts no delete of it, deletes the ConfigMap and exits 0

#### Scenario: Another API group is down
- **WHEN** `kubectl api-resources` prints the row of the kind `CronWorkflow` and exits 1, because an API group that the kind does not need is down, and the same command runs
- **THEN** the command deletes the CronWorkflow and the ConfigMap, prints no warning that the cluster does not serve the kind, and exits 0
