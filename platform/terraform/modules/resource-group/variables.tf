variable "name" {
  type        = string
  description = "IBM Cloud resource group name (e.g. library-modernization-dev)."
}

variable "tags" {
  type        = list(string)
  description = "Resource tags."
  default     = ["project:library-modernization", "owner:fictional-library"]
}
