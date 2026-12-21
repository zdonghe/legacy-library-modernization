output "id" {
  value       = ibm_resource_instance.event_streams.id
  description = "Event Streams instance ID."
}

output "crn" {
  value       = ibm_resource_instance.event_streams.crn
  description = "Event Streams CRN."
}
