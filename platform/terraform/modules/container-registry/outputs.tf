output "name" {
  value       = ibm_cr_namespace.this.name
  description = "Registry namespace."
}

output "id" {
  value       = ibm_cr_namespace.this.id
  description = "Registry namespace resource ID."
}
