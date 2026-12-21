terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.12.1"
    }
  }
  # Remote state guidance (do not enable without provisioning a bucket):
  # backend "ic" {
  #   bucket = "library-modernization-tfstate-${var.environment}"
  #   key    = "library-modernization/${var.environment}/terraform.tfstate"
  #   region = "us-south"
  # }
}

provider "ibm" {
  region = var.region
  # Credentials come from IC_API_KEY / IBMCLOUD_API_KEY environment variable; never commit keys.
}

module "resource_group" {
  source = "../../modules/resource-group"
  name   = "${var.project_name}-${var.environment}"
  tags   = local.tags
}

module "cloudant" {
  source            = "../../modules/cloudant"
  name              = "${var.project_name}-cloudant-${var.environment}"
  plan              = var.cloudant_plan
  location          = var.region
  resource_group_id = module.resource_group.id
  tags              = local.tags
}

module "event_streams" {
  count             = var.enable_event_streams ? 1 : 0
  source            = "../../modules/event-streams"
  name              = "${var.project_name}-event-streams-${var.environment}"
  plan              = var.event_streams_plan
  location          = var.region
  resource_group_id = module.resource_group.id
  tags              = local.tags
}

module "container_registry" {
  source            = "../../modules/container-registry"
  name              = "${var.registry_namespace}-${var.environment}"
  resource_group_id = module.resource_group.id
  tags              = local.tags
}

module "iam" {
  source = "../../modules/iam"
  name   = "${var.project_name}-${var.environment}-cicd"
  tags   = local.tags
}

module "openshift" {
  count             = var.enable_openshift ? 1 : 0
  source            = "../../modules/openshift"
  name              = "${var.project_name}-${var.environment}"
  resource_group_id = module.resource_group.id
  vpc_id            = var.vpc_id
  zone              = var.zone
  subnet_id         = var.subnet_id
  flavor            = var.openshift_flavor
  worker_count      = var.openshift_worker_count
  kube_version      = var.openshift_kube_version
  tags              = local.tags
}

module "monitoring" {
  source            = "../../modules/monitoring"
  enabled           = var.enable_instana
  name              = "${var.project_name}-instana-${var.environment}"
  plan              = var.instana_plan
  location          = var.region
  resource_group_id = module.resource_group.id
  tags              = local.tags
}

locals {
  tags = [
    "project:${var.project_name}",
    "environment:${var.environment}",
    "owner:fictional-library",
    "managed-by:terraform",
  ]
}
