# =============================================================================
# MediConnect Azure Deployment Variables
# =============================================================================

variable "project_name" {
  description = "Short lowercase project identifier used in Azure resource naming."
  type        = string
  default     = "mediconnect"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,16}$", var.project_name))
    error_message = "project_name must be 2-17 lowercase alphanumeric characters or hyphens, starting with a letter."
  }
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)."
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be one of: dev, staging, prod."
  }
}

variable "location" {
  description = "Azure region for all resources."
  type        = string
  default     = "southindia"
}

variable "name_suffix" {
  description = "Optional fixed suffix for globally unique Azure names (ACR, MySQL, Storage, Key Vault). Leave empty to auto-generate."
  type        = string
  default     = ""

  validation {
    condition     = var.name_suffix == "" || can(regex("^[a-z0-9]{3,8}$", var.name_suffix))
    error_message = "name_suffix must be empty or 3-8 lowercase alphanumeric characters."
  }
}

variable "tags" {
  description = "Additional resource tags merged onto all Azure resources."
  type        = map(string)
  default     = {}
}

# -----------------------------------------------------------------------------
# Networking
# -----------------------------------------------------------------------------

variable "vnet_cidr" {
  description = "CIDR block for the MediConnect Virtual Network."
  type        = string
  default     = "10.10.0.0/16"
}

variable "aks_subnet_cidr" {
  description = "CIDR block for the AKS nodes subnet."
  type        = string
  default     = "10.10.0.0/20"
}

variable "mysql_subnet_cidr" {
  description = "CIDR block for the Azure Database for MySQL Flexible Server delegated subnet."
  type        = string
  default     = "10.10.16.0/24"
}

variable "private_endpoints_subnet_cidr" {
  description = "CIDR block for private endpoints and internal load balancers."
  type        = string
  default     = "10.10.17.0/24"
}

# -----------------------------------------------------------------------------
# Azure Container Registry (ACR)
# -----------------------------------------------------------------------------

variable "acr_sku" {
  description = "ACR SKU tier (Basic, Standard, Premium)."
  type        = string
  default     = "Basic"

  validation {
    condition     = contains(["Basic", "Standard", "Premium"], var.acr_sku)
    error_message = "acr_sku must be Basic, Standard, or Premium."
  }
}

variable "image_tag" {
  description = "Container image tag deployed to AKS for all MediConnect services."
  type        = string
  default     = "1.0.0"
}

# -----------------------------------------------------------------------------
# Azure Kubernetes Service (AKS)
# -----------------------------------------------------------------------------

variable "kubernetes_version" {
  description = "AKS Kubernetes version. Leave null to use the region's default LTS version."
  type        = string
  default     = null
}

variable "aks_sku_tier" {
  description = "AKS control plane SKU tier (Free, Standard, Premium)."
  type        = string
  default     = "Free"

  validation {
    condition     = contains(["Free", "Standard", "Premium"], var.aks_sku_tier)
    error_message = "aks_sku_tier must be Free, Standard, or Premium."
  }
}

variable "aks_node_vm_size" {
  description = "VM size for the AKS default node pool."
  type        = string
  default     = "Standard_D2s_v3"
}

variable "aks_node_count" {
  description = "Initial/fixed node count for AKS default node pool (used when autoscaling is disabled)."
  type        = number
  default     = 2
}

variable "aks_enable_auto_scaling" {
  description = "Enable cluster autoscaler on the AKS default node pool."
  type        = bool
  default     = true
}

variable "aks_min_node_count" {
  description = "Minimum node count when AKS autoscaling is enabled."
  type        = number
  default     = 2
}

variable "aks_max_node_count" {
  description = "Maximum node count when AKS autoscaling is enabled."
  type        = number
  default     = 5
}

variable "aks_node_os_disk_gb" {
  description = "OS disk size in GB for AKS worker nodes."
  type        = number
  default     = 64
}

# -----------------------------------------------------------------------------
# Azure Database for MySQL Flexible Server
# -----------------------------------------------------------------------------

variable "enable_private_mysql" {
  description = "Deploy MySQL Flexible Server into a VNet delegated subnet with Private DNS (recommended). Set false only if public firewall access is required."
  type        = bool
  default     = true
}

variable "mysql_allowed_cidrs" {
  description = "List of public CIDR ranges allowed when enable_private_mysql is false."
  type        = list(string)
  default     = []
}

variable "mysql_version" {
  description = "Azure Database for MySQL Flexible Server engine version."
  type        = string
  default     = "8.4"

  validation {
    condition     = contains(["8.0.21", "8.4"], var.mysql_version)
    error_message = "mysql_version must be 8.0.21 or 8.4."
  }
}

variable "mysql_sku_name" {
  description = "MySQL Flexible Server SKU (e.g. B_Standard_B2s for dev/staging, GP_Standard_D2ds_v4 for prod)."
  type        = string
  default     = "B_Standard_B2s"
}

variable "mysql_storage_gb" {
  description = "Allocated storage in GB for MySQL Flexible Server."
  type        = number
  default     = 32
}

variable "mysql_backup_retention_days" {
  description = "Backup retention period in days (7-35)."
  type        = number
  default     = 7
}

variable "mysql_geo_redundant_backup" {
  description = "Enable geo-redundant backups for MySQL Flexible Server."
  type        = bool
  default     = false
}

variable "mysql_high_availability_mode" {
  description = "High availability mode for MySQL Flexible Server (Disabled, SameZone, ZoneRedundant)."
  type        = string
  default     = "Disabled"

  validation {
    condition     = contains(["Disabled", "SameZone", "ZoneRedundant"], var.mysql_high_availability_mode)
    error_message = "mysql_high_availability_mode must be Disabled, SameZone, or ZoneRedundant."
  }
}

variable "mysql_admin_username" {
  description = "Administrator login username for Azure MySQL Flexible Server."
  type        = string
  default     = "mediconnect_admin"
}

variable "mysql_admin_password" {
  description = "Optional MySQL administrator password. If null, a secure random password is generated and stored in Key Vault."
  type        = string
  default     = null
  sensitive   = true
}

# -----------------------------------------------------------------------------
# Storage & Key Vault
# -----------------------------------------------------------------------------

variable "storage_account_tier" {
  description = "Azure Storage Account performance tier (Standard or Premium)."
  type        = string
  default     = "Standard"
}

variable "storage_replication_type" {
  description = "Azure Storage Account replication type (LRS, GRS, RAGRS, ZRS)."
  type        = string
  default     = "LRS"
}

variable "clinical_documents_quota_gb" {
  description = "Quota in GB for the clinical-documents Azure File Share."
  type        = number
  default     = 50
}

variable "frontend_media_quota_gb" {
  description = "Quota in GB for the frontend-media Azure File Share."
  type        = number
  default     = 50
}

variable "key_vault_purge_protection" {
  description = "Enable purge protection on Azure Key Vault (recommended true for prod)."
  type        = bool
  default     = false
}

# -----------------------------------------------------------------------------
# Kubernetes Workloads & Application Configuration
# -----------------------------------------------------------------------------

variable "deploy_k8s_workloads" {
  description = "Deploy Kubernetes namespace, PVCs, secrets, ingress controller, and all 8 MediConnect workloads. Keep false on initial apply until images are pushed to ACR, then set true."
  type        = bool
  default     = false
}

variable "k8s_namespace" {
  description = "Kubernetes namespace for MediConnect workloads."
  type        = string
  default     = "mediconnect"
}

variable "install_ingress_controller" {
  description = "Install ingress-nginx via Helm when deploy_k8s_workloads is true."
  type        = bool
  default     = true
}

variable "ingress_host" {
  description = "Public DNS hostname for Ingress routing (optional; leave empty to match all hosts via IP)."
  type        = string
  default     = ""
}

variable "enable_tls" {
  description = "Enable HTTPS/TLS cookies and Ingress TLS secret configuration."
  type        = bool
  default     = false
}

variable "tls_secret_name" {
  description = "Kubernetes TLS secret name when enable_tls is true."
  type        = string
  default     = "mediconnect-tls-secret"
}

variable "django_allowed_hosts" {
  description = "Comma-separated DJANGO_ALLOWED_HOSTS value for frontend-portal."
  type        = string
  default     = "*"
}

variable "django_csrf_trusted_origins" {
  description = "Comma-separated DJANGO_CSRF_TRUSTED_ORIGINS value for frontend-portal."
  type        = string
  default     = "http://localhost:8080,http://127.0.0.1:8080"
}

variable "service_replicas" {
  description = "Replica count per MediConnect service."
  type        = map(number)
  default = {
    identity-service         = 1
    patient-provider-service = 1
    appointment-service      = 1
    clinical-service         = 1
    notification-service     = 1
    telehealth-service       = 1
    billing-service          = 1
    frontend-portal          = 1
  }
}

variable "django_secret_key" {
  description = "Optional shared DJANGO_SECRET_KEY/JWT_SECRET_KEY. Auto-generated if null."
  type        = string
  default     = null
  sensitive   = true
}

variable "internal_service_key" {
  description = "Optional shared INTERNAL_SERVICE_KEY for service-to-service calls. Auto-generated if null."
  type        = string
  default     = null
  sensitive   = true
}
