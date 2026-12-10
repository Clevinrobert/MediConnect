output "vnet_id" {
  value = azurerm_virtual_network.this.id
}

output "vnet_name" {
  value = azurerm_virtual_network.this.name
}

output "aks_subnet_id" {
  value = azurerm_subnet.aks.id
}

output "mysql_subnet_id" {
  value = var.enable_private_mysql ? azurerm_subnet.mysql[0].id : null
}

output "mysql_private_dns_zone_id" {
  value = var.enable_private_mysql ? azurerm_private_dns_zone.mysql[0].id : null
}

output "private_endpoints_subnet_id" {
  value = azurerm_subnet.private_endpoints.id
}
