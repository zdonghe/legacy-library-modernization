#!/usr/bin/env python3
"""Generates Terraform modules and dev/staging environments under platform/terraform/."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TF = ROOT / "platform" / "terraform"

FILES: dict[str, str] = {
    "modules/resource-group/main.tf": '''terraform {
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
''',
    "modules/resource-group/variables.tf": '''variable "name" {
  type        = string
  description = "IBM Cloud resource group name (e.g. library-modernization-dev)."
}

variable "tags" {
  type        = list(string)
  description = "Resource tags."
  default     = ["project:library-modernization", "owner:fictional-library"]
}
''',
    "modules/resource-group/outputs.tf": '''output "id" {
  value       = ibm_resource_group.this.id
  description = "Resource group ID."
}
''',
    "modules/cloudant/main.tf": '''terraform {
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
''',
    "modules/cloudant/variables.tf": '''variable "name" {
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
  type        = list(string)
  default     = ["project:library-modernization", "service:cloudant"]
}
''',
    "modules/cloudant/outputs.tf": '''output "id" {
  value       = ibm_resource_instance.cloudant.id
  description = "Cloudant resource instance ID."
}

output "crn" {
  value       = ibm_resource_instance.cloudant.crn
  description = "Cloudant resource CRN."
}

output "guid" {
  value       = ibm_resource_instance.cloudant.guid
  description = "Cloudant resource GUID."
}
''',
    "modules/event-streams/main.tf": '''terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
    }
  }
}

resource "ibm_resource_instance" "event_streams" {
  name              = var.name
  service           = "messagehub"
  plan              = var.plan
  location          = var.location
  resource_group_id = var.resource_group_id
  tags              = var.tags
}
''',
    "modules/event-streams/variables.tf": '''variable "name" {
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
  type        = list(string)
  default     = ["project:library-modernization", "service:event-streams"]
}
''',
    "modules/event-streams/outputs.tf": '''output "id" {
  value       = ibm_resource_instance.event_streams.id
  description = "Event Streams instance ID."
}

output "crn" {
  value       = ibm_resource_instance.event_streams.crn
  description = "Event Streams CRN."
}
''',
    "modules/container-registry/main.tf": '''terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
    }
  }
}

resource "ibm_cr_namespace" "this" {
  name              = var.name
  resource_group_id = var.resource_group_id
  tags              = var.tags
}
''',
    "modules/container-registry/variables.tf": '''variable "name" {
  type        = string
  description = "IBM Cloud Container Registry namespace (globally unique)."
}

variable "resource_group_id" {
  type        = string
  description = "Resource group ID."
}

variable "tags" {
  type        = list(string)
  default     = ["project:library-modernization", "service:container-registry"]
}
''',
    "modules/container-registry/outputs.tf": '''output "name" {
  value       = ibm_cr_namespace.this.name
  description = "Registry namespace."
}

output "id" {
  value       = ibm_cr_namespace.this.id
  description = "Registry namespace resource ID."
}
''',
    "modules/openshift/main.tf": '''terraform {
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
  name              = var.name
  vpc_id            = var.vpc_id
  flavor            = var.flavor
  worker_count      = var.worker_count
  zones {
    name      = var.zone
    subnet_id = var.subnet_id
  }
  kube_version      = var.kube_version
  resource_group_id = var.resource_group_id
  wait_till         = "IngressReady"
  tags              = var.tags
}
''',
    "modules/openshift/variables.tf": '''variable "name" {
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
  type        = list(string)
  default     = ["project:library-modernization", "service:openshift"]
}
''',
    "modules/openshift/outputs.tf": '''output "id" {
  value       = ibm_container_vpc_cluster.openshift.id
  description = "OpenShift cluster ID."
}

output "name" {
  value       = ibm_container_vpc_cluster.openshift.name
  description = "OpenShift cluster name."
}

output "public_service_endpoint" {
  value       = ibm_container_vpc_cluster.openshift.public_service_endpoint_url
  description = "Public OpenShift API endpoint (if enabled)."
}
''',
    "modules/iam/main.tf": '''terraform {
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
''',
    "modules/iam/variables.tf": '''variable "name" {
  type        = string
  description = "IAM service ID name."
}

variable "tags" {
  type        = list(string)
  default     = ["project:library-modernization", "service:iam"]
}
''',
    "modules/iam/outputs.tf": '''output "service_id" {
  value       = ibm_iam_service_id.modernization.id
  description = "IAM service ID."
}

output "iam_id" {
  value       = ibm_iam_service_id.modernization.iam_id
  description = "IAM ID."
}

output "api_key" {
  value       = ibm_iam_service_api_key.modernization.apikey
  sensitive   = true
  description = "Service API key (sensitive; read from protected state/output, never commit)."
}
''',
    "modules/monitoring/main.tf": '''terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
    }
  }
}

# Optional IBM Instana monitoring instance. Instana availability/plan depends on
# the IBM Cloud account; if unavailable, use the Prometheus/Grafana fallback and
# attach the Instana agent/OTLP endpoint documented in docs/runbooks/deployment.md.
resource "ibm_resource_instance" "instana" {
  count             = var.enabled ? 1 : 0
  name              = var.name
  service           = "instana"
  plan              = var.plan
  location          = var.location
  resource_group_id = var.resource_group_id
  tags              = var.tags
}
''',
    "modules/monitoring/variables.tf": '''variable "enabled" {
  type        = bool
  description = "Create IBM Instana instance (requires account entitlement/plan)."
  default     = false
}

variable "name" {
  type        = string
  description = "Instana instance name."
  default     = "library-instana-dev"
}

variable "plan" {
  type        = string
  description = "Instana plan."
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
  type        = list(string)
  default     = ["project:library-modernization", "service:instana"]
}
''',
    "modules/monitoring/outputs.tf": '''output "instana_id" {
  value       = try(ibm_resource_instance.instana[0].id, null)
  description = "Instana instance ID if enabled."
}

output "instana_crn" {
  value       = try(ibm_resource_instance.instana[0].crn, null)
  description = "Instana CRN if enabled."
}
''',
}

ENV_MAIN = '''terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ibm = {
      source  = "ibm-cloud/ibm"
      version = ">= 1.79.0, < 2.0.0"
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
'''

ENV_VARS = '''variable "project_name" {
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
'''

ENV_OUTPUTS = '''output "resource_group_id" {
  value       = module.resource_group.id
  description = "IBM Cloud resource group ID."
}

output "cloudant_id" {
  value       = module.cloudant.id
  description = "Cloudant instance ID."
}

output "cloudant_crn" {
  value       = module.cloudant.crn
  description = "Cloudant CRN."
}

output "event_streams_crn" {
  value       = try(module.event_streams[0].crn, null)
  description = "Event Streams CRN when enabled."
}

output "registry_namespace" {
  value       = module.container_registry.name
  description = "Container Registry namespace."
}

output "cicd_service_id" {
  value       = module.iam.service_id
  description = "CI/CD IAM service ID."
}

output "cicd_api_key" {
  value       = module.iam.api_key
  sensitive   = true
  description = "CI/CD API key (sensitive)."
}

output "openshift_cluster_id" {
  value       = try(module.openshift[0].id, null)
  description = "OpenShift cluster ID when enabled."
}

output "openshift_api_endpoint" {
  value       = try(module.openshift[0].public_service_endpoint, null)
  description = "OpenShift public API endpoint when enabled."
}

output "instana_id" {
  value       = module.monitoring.instana_id
  description = "Instana instance ID when enabled."
}
'''

ENV_TFVARS = '''# Copy to terraform.tfvars and fill local values. Never commit terraform.tfvars or state.
project_name             = "library-modernization"
environment              = "dev"
region                   = "us-south"
cloudant_plan            = "lite"
enable_event_streams     = false
registry_namespace       = "library-modernization"
enable_openshift         = false
vpc_id                   = ""
subnet_id                = ""
enable_instana           = false
'''

MODULE_README = '''# Terraform module: {name}

{description}

Credentials: provider reads `IC_API_KEY` (or `IBMCLOUD_API_KEY`) from the environment. Never commit `.tfvars`, state, or plan files. Run `terraform fmt -check` and `terraform validate` locally; `terraform plan/apply` require IBM Cloud credentials and are **unverified** in this local-only build.
'''

MODULES = {
    "resource-group": "Creates an IBM Cloud resource group for one environment.",
    "cloudant": "Creates an IBM Cloudant (`cloudantnosqldb`) instance used for notifications/audit documents.",
    "event-streams": "Optional IBM Event Streams (`messagehub`) instance for `loan-events`, `fine-events`, `notification-events`, `dead-letter-events`.",
    "container-registry": "Creates an IBM Cloud Container Registry namespace for service images.",
    "openshift": "Creates a Red Hat OpenShift on IBM Cloud VPC Gen2 cluster using caller-supplied VPC/subnet IDs.",
    "iam": "Creates an IAM service ID and API key for CI/CD and runtime integrations (key is sensitive; store in secrets manager/GitHub secrets).",
    "monitoring": "Optionally creates an IBM Instana instance; otherwise use the local Prometheus/Grafana + OTel fallback.",
}


def main() -> int:
    for rel, content in FILES.items():
        path = TF / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    for env in ("dev", "staging"):
        d = TF / "envs" / env
        d.mkdir(parents=True, exist_ok=True)
        (d / "main.tf").write_text(ENV_MAIN, encoding="utf-8", newline="\n")
        (d / "variables.tf").write_text(ENV_VARS, encoding="utf-8", newline="\n")
        (d / "outputs.tf").write_text(ENV_OUTPUTS, encoding="utf-8", newline="\n")
        tfvars = ENV_TFVARS.replace('environment              = "dev"', f'environment              = "{env}"')
        (d / "terraform.tfvars.example").write_text(tfvars, encoding="utf-8", newline="\n")
    for name, desc in MODULES.items():
        (TF / "modules" / name / "README.md").write_text(
            MODULE_README.format(name=name, description=desc), encoding="utf-8", newline="\n")
    (TF / "README.md").write_text('''# Terraform - IBM Cloud Infrastructure

Modules under `modules/` provision the IBM Cloud footprint for the fictional library:

- resource group
- IBM Cloudant (`cloudantnosqldb`) for `library_audit` / `library_notifications` documents
- optional IBM Event Streams (`messagehub`) for Kafka topics
- IBM Cloud Container Registry namespace
- IAM service ID + API key for CI/CD
- optional Red Hat OpenShift on IBM Cloud VPC Gen2 cluster (supply existing VPC/subnet IDs)
- optional IBM Instana instance

`envs/dev` and `envs/staging` wire the modules; both default OpenShift/Event Streams/Instana creation off so `terraform validate` works without account-specific inputs. Enable them via `terraform.tfvars` when credentials and entitlements exist.

## Local validation (executed)

```powershell
terraform fmt -check -recursive platform/terraform
cd platform/terraform/envs/dev
terraform init -backend=false
terraform validate
cd ../staging
terraform init -backend=false
terraform validate
```

Hosted/cloud `plan` and `apply` are **unverified** because no IBM Cloud credentials/CLI are available locally (see `docs/preflight.md`).

## Manual plan/apply when credentials exist

```bash
export IC_API_KEY="$IBMCLOUD_API_KEY"
cd platform/terraform/envs/dev
cp terraform.tfvars.example terraform.tfvars   # edit region, enable flags, VPC/subnet IDs
terraform init
terraform plan -out=dev.tfplan
terraform apply dev.tfplan
terraform output -json > /dev/null            # never commit state or plan files
```

Use remote state (IBM Cloud Object Storage `backend "ic"` block commented in `main.tf`) or Terraform Cloud for team use. State and `*.tfplan` are gitignored. The IAM API key output is sensitive; move it directly into GitHub/OpenShift secrets.

## OpenShift prerequisites when enabling `enable_openshift=true`

1. Provide an existing VPC ID and zone subnet ID (`vpc_id`, `zone`, `subnet_id`).
2. Verify OpenShift worker flavors and versions in the target region:
   ```bash
   ibmcloud oc flavors --zone us-south-1
   ibmcloud oc versions
   ```
   Update `openshift_flavor` / `openshift_kube_version` accordingly. The module's defaults are illustrative and must be checked against the account/region before apply.
3. After apply: `ibmcloud oc cluster config --cluster library-modernization-dev` then deploy with Helm (`platform/helm/library-platform`).

## Credentials and cost

No secrets or state are committed. Cloudant/Event Streams/Instana plans can incur cost depending on account; verify plan availability before applying. Local OSS fallbacks remain documented in `docs/preflight.md`.
''', encoding="utf-8", newline="\n")
    print("generated terraform modules and envs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
