variable "name" {
  type        = string
  description = "OpenShift cluster name."
}

variable "resource_group_id" {
  type        = string
  description = "Resource group ID."
}

variable "vpc_id" {
  type        = string
  description = "Existing VPC ID for the cluster."
}

variable "zone" {
  type        = string
  description = "Zone for the worker subnet, e.g. us-south-1."
  default     = "us-south-1"
}

variable "subnet_id" {
  type        = string
  description = "Existing subnet ID in the zone."
}

variable "flavor" {
  type        = string
  description = "Worker flavor (OpenShift-capable, e.g. bx2.4x16)."
  default     = "bx2.4x16"
}

variable "worker_count" {
  type        = number
  description = "Workers per zone."
  default     = 2
}

variable "kube_version" {
  type        = string
  description = "OpenShift version available in the region (verify with ibmcloud oc versions)."
  default     = "4.16_openshift"
}

variable "tags" {
  type    = list(string)
  default = ["project:library-modernization", "service:openshift"]
}
