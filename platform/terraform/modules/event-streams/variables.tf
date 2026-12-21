variable "name" {
  type        = string
  description = "Event Streams instance name."
}

variable "plan" {
  type        = string
  description = "Event Streams plan (lite/standard; lite is limited and availability varies)."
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
  default = ["project:library-modernization", "service:event-streams"]
}
