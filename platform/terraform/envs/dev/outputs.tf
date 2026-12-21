output "resource_group_id" {
  value       = module.resource_group.id
  description = "IBM Cloud resource group ID."
}

output "cloudant_id" {
  value       = module.cloudant.id
  description = "Cloudant instance ID."
}

output "cloudant_crn" {
  value       = module.cloudant.crn
  description = "Cloudant CRN."
}

output "event_streams_crn" {
  value       = try(module.event_streams[0].crn, null)
  description = "Event Streams CRN when enabled."
}

output "registry_namespace" {
  value       = module.container_registry.name
  description = "Container Registry namespace."
}

output "cicd_service_id" {
  value       = module.iam.service_id
  description = "CI/CD IAM service ID."
}

output "cicd_api_key" {
  value       = module.iam.api_key
  sensitive   = true
  description = "CI/CD API key (sensitive)."
}

output "openshift_cluster_id" {
  value       = try(module.openshift[0].id, null)
  description = "OpenShift cluster ID when enabled."
}

output "openshift_api_endpoint" {
  value       = try(module.openshift[0].public_service_endpoint, null)
  description = "OpenShift public API endpoint when enabled."
}

output "instana_id" {
  value       = module.monitoring.instana_id
  description = "Instana instance ID when enabled."
}
