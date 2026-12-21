variable "project_name" {
  type        = string
  description = "Project prefix for resource names."
  default     = "library-modernization"
}

variable "environment" {
  type        = string
  description = "Environment name (dev/staging)."
  default     = "dev"
}

variable "region" {
  type        = string
  description = "IBM Cloud region."
  default     = "us-south"
}

variable "cloudant_plan" {
  type        = string
  description = "Cloudant plan."
  default     = "lite"
}

variable "enable_event_streams" {
  type        = bool
  description = "Create IBM Event Streams instance instead of using Kafka/Redpanda or existing Event Streams."
  default     = false
}

variable "event_streams_plan" {
  type        = string
  description = "Event Streams plan."
  default     = "lite"
}

variable "registry_namespace" {
  type        = string
  description = "Globally unique container registry namespace prefix."
  default     = "library-modernization"
}

variable "enable_openshift" {
  type        = bool
  description = "Create a Red Hat OpenShift on IBM Cloud VPC Gen2 cluster (requires existing VPC/subnet IDs)."
  default     = false
}

variable "vpc_id" {
  type        = string
  description = "Existing VPC ID when enable_openshift=true."
  default     = ""
}

variable "zone" {
  type        = string
  description = "Zone for the OpenShift worker subnet."
  default     = "us-south-1"
}

variable "subnet_id" {
  type        = string
  description = "Existing subnet ID when enable_openshift=true."
  default     = ""
}

variable "openshift_flavor" {
  type        = string
  description = "OpenShift worker flavor."
  default     = "bx2.4x16"
}

variable "openshift_worker_count" {
  type        = number
  description = "Workers per zone."
  default     = 2
}

variable "openshift_kube_version" {
  type        = string
  description = "OpenShift version available in the region."
  default     = "4.16_openshift"
}

variable "enable_instana" {
  type        = bool
  description = "Create an IBM Instana instance (account entitlement/plan required)."
  default     = false
}

variable "instana_plan" {
  type        = string
  description = "Instana plan."
  default     = "lite"
}
