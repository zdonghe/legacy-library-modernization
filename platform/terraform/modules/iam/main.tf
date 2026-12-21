terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
    }
  }
}

resource "ibm_iam_service_id" "modernization" {
  name        = var.name
  description = "Service ID for Library Modernization CI/CD and runtime integrations (fictional client)."
  tags        = var.tags
}

resource "ibm_iam_service_api_key" "modernization" {
  name           = "${var.name}-key"
  iam_service_id = ibm_iam_service_id.modernization.iam_id
  description    = "API key for CI/CD pipeline (store in GitHub/OpenShift secrets; never commit)."
}
