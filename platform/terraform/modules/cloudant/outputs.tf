output "id" {
  value       = ibm_resource_instance.cloudant.id
  description = "Cloudant resource instance ID."
}

output "crn" {
  value       = ibm_resource_instance.cloudant.crn
  description = "Cloudant resource CRN."
}

output "guid" {
  value       = ibm_resource_instance.cloudant.guid
  description = "Cloudant resource GUID."
}
