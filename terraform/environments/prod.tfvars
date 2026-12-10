# =============================================================================
# MediConnect - Production Environment Terraform Variables
# =============================================================================

project_name = "mediconnect"
environment  = "prod"
location     = "southindia"

acr_sku                      = "Premium"
aks_sku_tier                 = "Standard"
aks_node_vm_size             = "Standard_D4s_v3"
aks_enable_auto_scaling      = true
aks_min_node_count           = 3
aks_max_node_count           = 8
enable_private_mysql         = true
mysql_version                = "8.4"
mysql_sku_name               = "GP_Standard_D2ds_v4"
mysql_storage_gb             = 128
mysql_backup_retention_days  = 30
mysql_geo_redundant_backup   = true
mysql_high_availability_mode = "ZoneRedundant"
storage_replication_type     = "GZRS"
key_vault_purge_protection   = true
install_ingress_controller   = true
enable_tls                   = false

service_replicas = {
  identity-service         = 2
  patient-provider-service = 2
  appointment-service      = 2
  clinical-service         = 2
  notification-service     = 2
  telehealth-service       = 2
  billing-service          = 2
  frontend-portal          = 2
}
