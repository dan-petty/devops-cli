# METADATA
# title: ConfigMap exceeds the Kubernetes annotation size limit
# description: >-
#   A client-side apply stores the rendered ConfigMap JSON in the
#   kubectl.kubernetes.io/last-applied-configuration annotation, which the
#   Kubernetes API server refuses past 262,144 bytes. Keep each ConfigMap at or
#   below 245,760 bytes (262,144 less a 16 KiB margin covering Trivy's
#   __defsec_metadata fields).
# scope: package
# custom:
#   id: USER-K8S-0001
#   severity: HIGH
#   recommended_action: Split the ConfigMap so its encoded JSON stays at or below 245,760 bytes.
#   input:
#     selector:
#       - type: kubernetes
package user.configmap_size

import rego.v1

max_bytes := 245760

deny contains msg if {
	input.kind == "ConfigMap"
	size := count(json.marshal(input))
	size > max_bytes
	msg := sprintf("ConfigMap %s encodes to %d bytes (limit %d bytes)", [input.metadata.name, size, max_bytes])
}
