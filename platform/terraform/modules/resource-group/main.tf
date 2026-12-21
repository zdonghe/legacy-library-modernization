terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
    }
  }
}

resource "ibm_resource_group" "this" {
  name = var.name
  tags = var.tags
}
