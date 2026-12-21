variable "enabled" {
  type        = bool
  description = "Create IBM Instana instance (requires account entitlement/plan)."
  default     = false
}

variable "name" {
  type        = string
  description = "Instana instance name."
  default     = "library-instana-dev"
}

variable "plan" {
  type        = string
  description = "Instana plan."
  default     = "lite"
}

variable "location" {
  type        = string
  description = "IBM Cloud location."
  default     = "us-south"
}

variable "resource_group_id" {
  type        = string
  description = "Resource group ID."
}

variable "tags" {
  type    = list(string)
  default = ["project:library-modernization", "service:instana"]
}
