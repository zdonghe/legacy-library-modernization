output "service_id" {
  value       = ibm_iam_service_id.modernization.id
  description = "IAM service ID."
}

output "iam_id" {
  value       = ibm_iam_service_id.modernization.iam_id
  description = "IAM ID."
}

output "api_key" {
  value       = ibm_iam_service_api_key.modernization.apikey
  sensitive   = true
  description = "Service API key (sensitive; read from protected state/output, never commit)."
}
