output "storage_account_id" {
  value = azurerm_storage_account.this.id
}

output "storage_account_name" {
  value = azurerm_storage_account.this.name
}

output "storage_primary_access_key" {
  value     = azurerm_storage_account.this.primary_access_key
  sensitive = true
}

output "clinical_documents_share_name" {
  value = azurerm_storage_share.clinical_documents.name
}

output "frontend_media_share_name" {
  value = azurerm_storage_share.frontend_media.name
}
