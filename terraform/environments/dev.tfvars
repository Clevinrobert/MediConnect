# =============================================================================
# MediConnect - Development Environment Terraform Variables
# =============================================================================

project_name = "mediconnect"
environment  = "dev"
location     = "southindia"

acr_sku                      = "Basic"
aks_sku_tier                 = "Free"
aks_node_vm_size             = "Standard_D2s_v5"
aks_enable_auto_scaling      = true
aks_min_node_count           = 2
aks_max_node_count           = 4
enable_private_mysql         = true
mysql_version                = "8.4"
mysql_sku_name               = "B_Standard_B2s"
mysql_storage_gb             = 32
mysql_backup_retention_days  = 7
mysql_geo_redundant_backup   = false
mysql_high_availability_mode = "Disabled"
storage_replication_type     = "LRS"
key_vault_purge_protection   = false
install_ingress_controller   = true
enable_tls                   = false
