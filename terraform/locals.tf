locals {
  suffix_clean = var.name_suffix != "" ? var.name_suffix : random_string.suffix.result
  name_prefix  = "${var.project_name}-${var.environment}"

  # Globally unique Azure resource names (alphanumeric constraints respected)
  acr_name       = substr(replace("${var.project_name}${var.environment}acr${local.suffix_clean}", "-", ""), 0, 50)
  mysql_name     = substr("${local.name_prefix}-mysql-${local.suffix_clean}", 0, 63)
  storage_name   = substr(replace("${var.project_name}${var.environment}st${local.suffix_clean}", "-", ""), 0, 24)
  key_vault_name = substr("${var.project_name}-${var.environment}-kv-${local.suffix_clean}", 0, 24)
  aks_name       = "${local.name_prefix}-aks"
  rg_name        = "${local.name_prefix}-rg"
  vnet_name      = "${local.name_prefix}-vnet"
  log_workspace  = "${local.name_prefix}-logs"

  common_tags = merge(
    {
      Project     = "MediConnect"
      Environment = var.environment
      ManagedBy   = "Terraform"
    },
    var.tags
  )

  # Authoritative database names mapped to service keys
  databases = {
    identity         = "mediconnect_identity"
    patient_provider = "mediconnect_patient_provider"
    appointment      = "mediconnect_appointment"
    clinical         = "mediconnect_clinical"
    notification     = "mediconnect_notification"
    telehealth       = "mediconnect_telehealth"
    billing          = "mediconnect_billing"
    frontend         = "mediconnect"
  }

  # Least-privilege MySQL application usernames per service
  db_users = {
    identity         = "mediconnect_identity_app"
    patient_provider = "mediconnect_patient_provider_app"
    appointment      = "mediconnect_appointment_app"
    clinical         = "mediconnect_clinical_app"
    notification     = "mediconnect_notification_app"
    telehealth       = "mediconnect_telehealth_app"
    billing          = "mediconnect_billing_app"
    frontend         = "mediconnect_frontend_app"
  }
}
