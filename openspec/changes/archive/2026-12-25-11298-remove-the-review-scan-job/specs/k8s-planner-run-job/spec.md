## REMOVED Requirements

### Requirement: A suspended CronJob holds the planner run pod
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.

### Requirement: The pod holds two writable volumes and two read-only ones
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.

### Requirement: The pod holds no credential and no token
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.

### Requirement: The pod runs as UID 1000 with no privilege
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.

### Requirement: The run Job caps CPU and memory
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.

### Requirement: The Role allows get on the CronJob
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.

### Requirement: The admission policy admits the planner shape
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: The requirement "The policy pins the image and the account of a Job of the Service" of `roadmap-implement-runner` holds the one shape of a Job.

### Requirement: The kustomization and deploy-stack hold the new files
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.

### Requirement: deploy-stack renders the credential-free sandbox ConfigMap
**Reason**: The capability described the pod that mounted this ConfigMap, and that pod is gone (#11298).
**Migration**: The requirement "deploy-stack renders the credential-free sandbox ConfigMap" of `devops-configmap-layering` replaces it.

### Requirement: The sandbox ConfigMap drops every credential key at any depth
**Reason**: The capability described the pod that mounted this ConfigMap, and that pod is gone (#11298).
**Migration**: The requirement "The sandbox ConfigMap drops every credential key at any depth" of `devops-configmap-layering` replaces it.

### Requirement: The sandbox ConfigMap keeps a number under a credential-like name
**Reason**: The capability described the pod that mounted this ConfigMap, and that pod is gone (#11298).
**Migration**: The requirement "The sandbox ConfigMap keeps a number under a credential-like name" of `devops-configmap-layering` replaces it.

### Requirement: The sandbox ConfigMap keeps the name and the data key the run Job mounts
**Reason**: The capability described the pod that mounted this ConfigMap, and that pod is gone (#11298).
**Migration**: The requirement "The sandbox ConfigMap keeps its name and its data key" of `devops-configmap-layering` replaces it.

### Requirement: teardown-stack deletes the sandbox ConfigMap
**Reason**: The capability described the pod that mounted this ConfigMap, and that pod is gone (#11298).
**Migration**: The requirement "teardown-stack deletes the sandbox ConfigMap" of `devops-configmap-layering` replaces it.

### Requirement: A dry run names the sandbox ConfigMap and prints no value of it
**Reason**: The capability described the pod that mounted this ConfigMap, and that pod is gone (#11298).
**Migration**: The requirement "A dry run names the sandbox ConfigMap and prints no value of it" of `devops-configmap-layering` replaces it.

### Requirement: A test names each credential key of the rendered config
**Reason**: The capability described the pod that mounted this ConfigMap, and that pod is gone (#11298).
**Migration**: The requirement "A test names each credential key of the rendered config" of `devops-configmap-layering` replaces it.

### Requirement: Daily review-data workflow populates offline scanner caches
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.

### Requirement: Direct review executor is restricted to scan Jobs
**Reason**: No review gets the direct executor (ADR 0081, #11298).
**Migration**: The requirement "A review runs its tools in the sandbox or not at all" of `review-tool-sandbox` replaces it.

### Requirement: Review step launches one scan Job per judged head and judges findings
**Reason**: No code started the scan Job, and ADR 0081 removes its parts (#11298).
**Migration**: None. The checks of a pull request scan its change.
