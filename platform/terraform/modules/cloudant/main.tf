terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
    }
  }
}

resource "ibm_resource_instance" "cloudant" {
  name              = var.name
  service           = "cloudantnosqldb"
  plan              = var.plan
  location          = var.location
  resource_group_id = var.resource_group_id
  tags              = var.tags
}
