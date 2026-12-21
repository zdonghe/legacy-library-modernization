variable "name" {
  type        = string
  description = "IBM Cloud Container Registry namespace (globally unique)."
}

variable "resource_group_id" {
  type        = string
  description = "Resource group ID."
}

variable "tags" {
  type    = list(string)
  default = ["project:library-modernization", "service:container-registry"]
}
