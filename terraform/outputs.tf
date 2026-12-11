output "resource_group_name" {
  description = "Azure Resource Group containing all MediConnect resources."
  value       = azurerm_resource_group.this.name
}

output "aks_cluster_name" {
  description = "Name of the AKS cluster."
  value       = module.aks.cluster_name
}

output "aks_get_credentials_command" {
  description = "Azure CLI command to configure kubectl for the AKS cluster."
  value       = "az aks get-credentials --resource-group ${azurerm_resource_group.this.name} --name ${module.aks.cluster_name} --overwrite-existing"
}

output "acr_name" {
  description = "Azure Container Registry name."
  value       = module.acr.acr_name
}

output "acr_login_server" {
  description = "Azure Container Registry login server FQDN."
  value       = module.acr.acr_login_server
}

output "mysql_server_name" {
  description = "Azure Database for MySQL Flexible Server name."
  value       = module.database.mysql_server_name
}

output "mysql_fqdn" {
  description = "Azure Database for MySQL Flexible Server FQDN."
  value       = module.database.mysql_fqdn
}

output "mysql_admin_username" {
  description = "Azure MySQL Flexible Server administrator username."
  value       = var.mysql_admin_username
}

output "database_names" {
  description = "Logical MySQL databases created for MediConnect services."
  value       = module.database.database_names
}

output "db_users" {
  description = "Least-privilege MySQL usernames provisioned per service."
  value       = local.db_users
}

output "storage_account_name" {
  description = "Azure Storage Account name for Azure Files shares."
  value       = module.storage.storage_account_name
}

output "key_vault_name" {
  description = "Azure Key Vault name storing generated secrets."
  value       = module.keyvault.key_vault_name
}

output "image_tag" {
  description = "Configured container image tag."
  value       = var.image_tag
}

output "ingress_ip" {
  description = "Public IP assigned to the MediConnect Ingress (when deploy_k8s_workloads = true)."
  value       = length(module.k8s_app) > 0 ? module.k8s_app[0].ingress_load_balancer_ip : null
}

output "monitoring_alert_group_id" {
  description = "Azure Monitor email action group ID, or null when monitor_alert_email is empty."
  value       = try(azurerm_monitor_action_group.alerts[0].id, null)
}
