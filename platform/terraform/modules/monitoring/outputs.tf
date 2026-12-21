output "instana_id" {
  value       = try(ibm_resource_instance.instana[0].id, null)
  description = "Instana instance ID if enabled."
}

output "instana_crn" {
  value       = try(ibm_resource_instance.instana[0].crn, null)
  description = "Instana CRN if enabled."
}
