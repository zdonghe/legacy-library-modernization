output "id" {
  value       = ibm_container_vpc_cluster.openshift.id
  description = "OpenShift cluster ID."
}

output "name" {
  value       = ibm_container_vpc_cluster.openshift.name
  description = "OpenShift cluster name."
}

output "public_service_endpoint" {
  value       = ibm_container_vpc_cluster.openshift.public_service_endpoint_url
  description = "Public OpenShift API endpoint (if enabled)."
}
