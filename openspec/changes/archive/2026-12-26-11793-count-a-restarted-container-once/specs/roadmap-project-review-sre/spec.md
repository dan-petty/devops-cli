## ADDED Requirements

### Requirement: The Service memory counts each container one time
The project review SHALL give the memory saturation of the Service as the highest peak of one container against its limit, and the memory use of the Service as the highest total of all containers at one time of the window. A second series of a restarted container MUST NOT add to either value. A pod that ended before another pod started MUST NOT add to the memory use.

#### Scenario: A restart and a rollout in the window
- **WHEN** a pod uses 90 bytes and ends, then one pod uses 100 bytes, restarts with another `id` and uses 80 bytes, a second pod uses 40 bytes beside it, and each limit is 200 bytes
- **THEN** the saturation is 0.5 and the memory use is 140 bytes, in the catalog and in the SRE section
