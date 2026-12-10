# MediConnect Azure Terraform Deployment

This directory provisions the full Azure infrastructure and Kubernetes workloads for MediConnect using Terraform.

## Architecture Provisioned

| Layer | Azure / Kubernetes Resources |
| --- | --- |
| **Networking** | Virtual Network (`10.10.0.0/16`), AKS subnet, MySQL delegated subnet, Private Endpoints subnet, NSG, Private DNS (`privatelink.mysql.database.azure.com`) |
| **Container Registry** | Azure Container Registry (ACR) with `AcrPull` RBAC assigned to AKS kubelet identity (`admin_enabled = false`) |
| **Database** | Azure Database for MySQL Flexible Server (TLS `require_secure_transport = ON`, UTF8MB4) + 8 isolated databases |
| **Storage** | Azure Storage Account + Azure File Shares (`clinical-documents`, `frontend-media`) mounted as RWX PVCs (`azurefile-csi`) |
| **Secrets & Monitoring** | Azure Key Vault (RBAC-enabled, storing generated secrets) + Log Analytics Workspace (AKS Container Insights) |
| **Compute & Ingress** | Azure Kubernetes Service (OIDC + Workload Identity + Azure CNI Overlay), `ingress-nginx` (Helm), 8 Deployments + Services + Ingress |

## Prerequisites

- [Terraform](https://developer.hashicorp.com/terraform/downloads) `>= 1.6.0`
- [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) (`az login` completed)
- `kubectl` and Docker (or use `-UseCloudBuild` / `USE_CLOUD_BUILD=true` to build in ACR without local Docker)
- Python 3 (for `scripts/init_databases.py`)

## Deployment Steps (Two-Phase Apply)

### 1. Configure Variables & Optional Remote State

```powershell
cd terraform
Copy-Item terraform.tfvars.example terraform.tfvars
# Optional: Copy-Item backend.tf.example backend.tf and configure azurerm remote state
```

### 2. Phase 1 — Provision Core Azure Infrastructure

Keep `deploy_k8s_workloads = false` in `terraform.tfvars` so AKS, ACR, MySQL, Storage, and Key Vault are created before Kubernetes pods attempt to pull images:

```powershell
terraform init
terraform plan -out tfplan
terraform apply tfplan
```

### 3. Build & Push All 8 Container Images to ACR

PowerShell (local Docker or `-UseCloudBuild` via ACR Tasks):

```powershell
.\scripts\build_and_push_images.ps1
# Or without local Docker:
.\scripts\build_and_push_images.ps1 -UseCloudBuild
```

Bash:

```bash
./scripts/build_and_push_images.sh
# Or: USE_CLOUD_BUILD=true ./scripts/build_and_push_images.sh
```

### 4. Phase 2 — Deploy Kubernetes Workloads & Ingress

Update `terraform.tfvars` (or pass `-var`) to enable Kubernetes workloads:

```powershell
terraform apply -var="deploy_k8s_workloads=true"
```

Configure `kubectl` using the output command:

```powershell
az aks get-credentials --resource-group $(terraform output -raw resource_group_name) --name $(terraform output -raw aks_cluster_name) --overwrite-existing
```

### 5. Provision Least-Privilege MySQL Users & Run Migrations

Run the bootstrap script (executes ephemeral pods inside AKS so private VNet MySQL is reachable):

```powershell
python .\scripts\init_databases.py --seed-roles
```

Restart deployments if pods came up before migrations completed:

```powershell
kubectl rollout restart deployment -n mediconnect
kubectl get pods -n mediconnect
kubectl get ingress -n mediconnect
```

## Teardown

```powershell
terraform destroy -var="deploy_k8s_workloads=true"
```

## Azure DevOps CI/CD Pipeline

The root [azure-pipelines.yml](../azure-pipelines.yml) runs CI automatically and performs a gated Azure deployment only when a deployment environment is selected. See the [Azure DevOps setup guide](../AZURE_DEVOPS_SETUP.md) for branch mapping, remote-state setup, service connection permissions, variable groups, and environment approvals.

Terraform provisions the Log Analytics workspace used by AKS Container Insights, sends selected AKS control-plane logs to that workspace, and creates metric alerts for AKS node CPU/memory and MySQL CPU/storage. Set `monitor_alert_email` to create an email action group; otherwise, alerts appear in Azure Monitor without email notifications. Azure DevOps can set the optional `MONITOR_ALERT_EMAIL` variable in the environment variable group. Alert thresholds are defined in `monitoring.tf`.
