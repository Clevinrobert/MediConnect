# =============================================================================
# MediConnect Azure Infrastructure & Kubernetes Composition
# =============================================================================

resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

resource "random_password" "mysql_admin" {
  count            = var.mysql_admin_password == null ? 1 : 0
  length           = 24
  special          = true
  override_special = "!@#^*_+"
}

resource "random_password" "db_app_passwords" {
  for_each = local.db_users

  length           = 24
  special          = true
  override_special = "!@#^*_+"
}

resource "random_password" "django_secret_key" {
  count   = var.django_secret_key == null ? 1 : 0
  length  = 64
  special = false
}

resource "random_password" "internal_service_key" {
  count   = var.internal_service_key == null ? 1 : 0
  length  = 32
  special = false
}

locals {
  mysql_admin_password = var.mysql_admin_password != null ? var.mysql_admin_password : random_password.mysql_admin[0].result
  django_secret_key    = var.django_secret_key != null ? var.django_secret_key : random_password.django_secret_key[0].result
  internal_service_key = var.internal_service_key != null ? var.internal_service_key : random_password.internal_service_key[0].result
  db_passwords         = { for k, p in random_password.db_app_passwords : k => p.result }

  keyvault_secrets = merge(
    {
      "mysql-admin-password" = local.mysql_admin_password
      "django-secret-key"    = local.django_secret_key
      "jwt-secret-key"       = local.django_secret_key
      "internal-service-key" = local.internal_service_key
    },
    {
      for k, pw in local.db_passwords :
      "db-password-${replace(k, "_", "-")}" => pw
    }
  )
}

resource "azurerm_resource_group" "this" {
  name     = local.rg_name
  location = var.location
  tags     = local.common_tags
}

module "networking" {
  source = "./modules/networking"

  resource_group_name           = azurerm_resource_group.this.name
  location                      = azurerm_resource_group.this.location
  vnet_name                     = local.vnet_name
  vnet_cidr                     = var.vnet_cidr
  aks_subnet_cidr               = var.aks_subnet_cidr
  mysql_subnet_cidr             = var.mysql_subnet_cidr
  private_endpoints_subnet_cidr = var.private_endpoints_subnet_cidr
  enable_private_mysql          = var.enable_private_mysql
  tags                          = local.common_tags
}

module "monitoring" {
  source = "./modules/monitoring"

  name                = local.log_workspace
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  tags                = local.common_tags
}

module "acr" {
  source = "./modules/acr"

  name                = local.acr_name
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  sku                 = var.acr_sku
  tags                = local.common_tags
}

module "storage" {
  source = "./modules/storage"

  name                        = local.storage_name
  resource_group_name         = azurerm_resource_group.this.name
  location                    = azurerm_resource_group.this.location
  account_tier                = var.storage_account_tier
  replication_type            = var.storage_replication_type
  clinical_documents_quota_gb = var.clinical_documents_quota_gb
  frontend_media_quota_gb     = var.frontend_media_quota_gb
  tags                        = local.common_tags
}

module "keyvault" {
  source = "./modules/keyvault"

  name                     = local.key_vault_name
  resource_group_name      = azurerm_resource_group.this.name
  location                 = azurerm_resource_group.this.location
  purge_protection_enabled = var.key_vault_purge_protection
  secrets                  = local.keyvault_secrets
  tags                     = local.common_tags
}

module "database" {
  source = "./modules/database"

  name                   = local.mysql_name
  resource_group_name    = azurerm_resource_group.this.name
  location               = azurerm_resource_group.this.location
  mysql_version          = var.mysql_version
  sku_name               = var.mysql_sku_name
  storage_gb             = var.mysql_storage_gb
  backup_retention_days  = var.mysql_backup_retention_days
  geo_redundant_backup   = var.mysql_geo_redundant_backup
  high_availability_mode = var.mysql_high_availability_mode
  administrator_login    = var.mysql_admin_username
  administrator_password = local.mysql_admin_password
  enable_private_mysql   = var.enable_private_mysql
  delegated_subnet_id    = module.networking.mysql_subnet_id
  private_dns_zone_id    = module.networking.mysql_private_dns_zone_id
  allowed_cidrs          = var.mysql_allowed_cidrs
  databases              = local.databases
  tags                   = local.common_tags

  # The server needs the VNet-to-private-DNS link to exist before creation.
  # Passing only the DNS zone ID does not depend on that link resource.
  depends_on = [module.networking]
}

module "aks" {
  source = "./modules/aks"

  name                       = local.aks_name
  resource_group_name        = azurerm_resource_group.this.name
  location                   = azurerm_resource_group.this.location
  dns_prefix                 = local.aks_name
  kubernetes_version         = var.kubernetes_version
  sku_tier                   = var.aks_sku_tier
  node_vm_size               = var.aks_node_vm_size
  node_count                 = var.aks_node_count
  enable_auto_scaling        = var.aks_enable_auto_scaling
  min_node_count             = var.aks_min_node_count
  max_node_count             = var.aks_max_node_count
  node_os_disk_gb            = var.aks_node_os_disk_gb
  aks_subnet_id              = module.networking.aks_subnet_id
  acr_id                     = module.acr.acr_id
  key_vault_id               = module.keyvault.key_vault_id
  log_analytics_workspace_id = module.monitoring.workspace_id
  tags                       = local.common_tags
}

module "k8s_app" {
  count  = var.deploy_k8s_workloads ? 1 : 0
  source = "./modules/k8s_app"

  namespace                     = var.k8s_namespace
  acr_login_server              = module.acr.acr_login_server
  image_tag                     = var.image_tag
  mysql_fqdn                    = module.database.mysql_fqdn
  databases                     = local.databases
  db_users                      = local.db_users
  db_passwords                  = local.db_passwords
  mysql_admin_username          = var.mysql_admin_username
  mysql_admin_password          = local.mysql_admin_password
  django_secret_key             = local.django_secret_key
  internal_service_key          = local.internal_service_key
  storage_account_name          = module.storage.storage_account_name
  storage_account_key           = module.storage.storage_primary_access_key
  clinical_documents_share_name = module.storage.clinical_documents_share_name
  frontend_media_share_name     = module.storage.frontend_media_share_name
  clinical_documents_quota_gb   = var.clinical_documents_quota_gb
  frontend_media_quota_gb       = var.frontend_media_quota_gb
  install_ingress_controller    = var.install_ingress_controller
  ingress_host                  = var.ingress_host
  enable_tls                    = var.enable_tls
  tls_secret_name               = var.tls_secret_name
  django_allowed_hosts          = var.django_allowed_hosts
  django_csrf_trusted_origins   = var.django_csrf_trusted_origins
  service_replicas              = var.service_replicas

  depends_on = [
    module.aks,
    module.database,
    module.storage,
  ]
}
