variable "name" {
  type        = string
  description = "Cloudant instance name."
}

variable "plan" {
  type        = string
  description = "Cloudant plan (lite or standard; lite availability varies by account)."
  default     = "lite"
}

variable "location" {
  type        = string
  description = "IBM Cloud location, e.g. us-south or ca-tor."
  default     = "us-south"
}

variable "resource_group_id" {
  type        = string
  description = "Resource group ID."
}

variable "tags" {
  type    = list(string)
  default = ["project:library-modernization", "service:cloudant"]
}
