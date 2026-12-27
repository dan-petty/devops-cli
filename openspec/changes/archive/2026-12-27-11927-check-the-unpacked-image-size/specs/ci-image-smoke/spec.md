## ADDED Requirements

### Requirement: The size check adds the unpacked layers
The size check of `.github/scripts/image-smoke.sh` SHALL add the sizes that `docker history` gives for the layers of the `runner` or `mcp-server` image. It SHALL run after a container of the image ran. It SHALL print the sum and the limit of the image. It SHALL fail when the sum is over the limit, when the sum is 0 and when `docker history` fails.

#### Scenario: The unpacked layers are over the limit
- **WHEN** the sum of the layers is over the limit of the image, and `docker image inspect` gives a size under the limit
- **THEN** the log shows the sum and the limit, and the check fails

#### Scenario: Docker counts the packed and the unpacked layers together
- **WHEN** the sum of the layers is under the limit of the image, and `docker image inspect` gives a size over the limit
- **THEN** the check passes

#### Scenario: Docker gives no size
- **WHEN** `docker history` fails or gives 0 for each layer
- **THEN** the check fails
