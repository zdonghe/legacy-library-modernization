terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
    }
  }
}

# Optional IBM Instana monitoring instance. Instana availability/plan depends on
# the IBM Cloud account; if unavailable, use the Prometheus/Grafana fallback and
# attach the Instana agent/OTLP endpoint documented in docs/runbooks/deployment.md.
resource "ibm_resource_instance" "instana" {
  count             = var.enabled ? 1 : 0
  name              = var.name
  service           = "instana"
  plan              = var.plan
  location          = var.location
  resource_group_id = var.resource_group_id
  tags              = var.tags
}
