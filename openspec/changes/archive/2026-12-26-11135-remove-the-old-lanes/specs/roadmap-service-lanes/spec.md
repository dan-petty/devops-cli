## REMOVED Requirements

### Requirement: Each row runs in a lane of its own
**Reason**: The Service runs no rows, so it has no lane worker, no trigger queue and no poll loop (ADR 0049, #11135).
**Migration**: None. One sweep of a repository runs its rows one after the other, and the units of work run in Workflows of their own.

### Requirement: A round of one lane does not wait for a round of another lane
**Reason**: The Service runs no rows, so it has no lane worker, no trigger queue and no poll loop (ADR 0049, #11135).
**Migration**: None. One sweep of a repository runs its rows one after the other, and the units of work run in Workflows of their own.

### Requirement: The setting service.lanes groups rows into a lane
**Reason**: No code reads the setting, because the Service has no lane (#11135).
**Migration**: Delete `service.lanes` from a configuration that holds it. The settings ignore an unknown key of the section `service`.

### Requirement: Each lane works in a clone of its own
**Reason**: The Service runs no rows, so it has no lane worker, no trigger queue and no poll loop (ADR 0049, #11135).
**Migration**: The requirement "One clone of a repository serves the sweep, the metrics job and the cleanup" of `roadmap-sweep` replaces it.

### Requirement: A trigger carries an optional subject
**Reason**: The Service runs no rows, so it has no lane worker, no trigger queue and no poll loop (ADR 0049, #11135).
**Migration**: The requirement "A round gives the subjects of its batch to its rows" of `roadmap-scoped-updates` holds the subjects of a batch.

### Requirement: The lanes of one poll share one read of the issue events
**Reason**: One sweep runs the rows of a repository with one store, so no cache of a poll exists (#11135).
**Migration**: None.

### Requirement: The app state holds each lane's table and clone directory
**Reason**: The Service runs no rows, so it has no lane worker, no trigger queue and no poll loop (ADR 0049, #11135).
**Migration**: None.

### Requirement: Subject first round
**Reason**: The Service runs no rows, so it has no lane worker, no trigger queue and no poll loop (ADR 0049, #11135).
**Migration**: The requirement "A round gives the subjects of its batch to its rows" of `roadmap-scoped-updates` replaces it.

### Requirement: A row that reads the job clone declares it
**Reason**: The capability described the lanes, and they are gone (#11135).
**Migration**: The requirement "A row that reads the job clone declares it" of `roadmap-sweep` replaces it.

### Requirement: Each runner that reads the clone fails without one and names its row
**Reason**: The capability described the lanes, and they are gone (#11135).
**Migration**: The requirement "Each runner that reads the clone fails without one and names its row" of `roadmap-sweep` replaces it.

### Requirement: The due table holds no incident cluster row
**Reason**: The capability described the lanes, and they are gone (#11135).
**Migration**: The requirement "The due table holds no incident cluster row" of `roadmap-due-table-naming` replaces it.

### Requirement: Lane clone sync runs fetch, symbolic-ref, and checkout without redundant git calls
**Reason**: The capability described the lanes, and they are gone (#11135).
**Migration**: The requirement "The sync of a clone runs fetch, symbolic-ref and checkout without redundant git calls" of `roadmap-sweep` replaces it.
