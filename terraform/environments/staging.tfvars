# =============================================================================
# MediConnect - Staging Environment Terraform Variables
# =============================================================================

project_name = "mediconnect"
environment  = "staging"
location     = "southindia"

acr_sku                      = "Standard"
aks_sku_tier                 = "Free"
aks_node_vm_size             = "Standard_D2s_v3"
aks_enable_auto_scaling      = true
aks_min_node_count           = 2
aks_max_node_count           = 5
enable_private_mysql         = true
mysql_version                = "8.4"
mysql_sku_name               = "GP_Standard_D2ds_v4"
mysql_storage_gb             = 64
mysql_backup_retention_days  = 14
mysql_geo_redundant_backup   = false
mysql_high_availability_mode = "SameZone"
storage_replication_type     = "ZRS"
key_vault_purge_protection   = false
install_ingress_controller   = true
enable_tls                   = false
