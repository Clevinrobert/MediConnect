resource "azurerm_storage_account" "this" {
  name                            = var.name
  resource_group_name             = var.resource_group_name
  location                        = var.location
  account_tier                    = var.account_tier
  account_replication_type        = var.replication_type
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = true
  tags                            = var.tags
}

resource "azurerm_storage_share" "clinical_documents" {
  name               = "clinical-documents"
  storage_account_id = azurerm_storage_account.this.id
  quota              = var.clinical_documents_quota_gb
}

resource "azurerm_storage_share" "frontend_media" {
  name               = "frontend-media"
  storage_account_id = azurerm_storage_account.this.id
  quota              = var.frontend_media_quota_gb
}
