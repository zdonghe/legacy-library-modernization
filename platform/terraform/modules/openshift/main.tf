terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
    }
  }
}

# Red Hat OpenShift on IBM Cloud (VPC Gen2). The caller supplies an existing VPC
# and one subnet per zone. For OpenShift the cluster flavor/version must be an
# OpenShift-capable flavor and version available in the target region; verify
# with `ibmcloud oc flavors --zone <zone>` before apply. Classic clusters are
# intentionally not used (VPC Gen2 is the current default).
resource "ibm_container_vpc_cluster" "openshift" {
  name         = var.name
  vpc_id       = var.vpc_id
  flavor       = var.flavor
  worker_count = var.worker_count
  zones {
    name      = var.zone
    subnet_id = var.subnet_id
  }
  kube_version      = var.kube_version
  resource_group_id = var.resource_group_id
  wait_till         = "IngressReady"
  tags              = var.tags
}
