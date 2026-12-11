# Azure Monitor wiring kept in the root module so the AKS cluster can depend on
# the Log Analytics workspace without creating a Terraform module cycle.

variable "monitor_alert_email" {
  description = "Optional email address for Azure Monitor alerts. Leave empty to create portal-only alerts."
  type        = string
  default     = ""
}

data "azurerm_monitor_diagnostic_categories" "aks" {
  resource_id = module.aks.cluster_id
}

locals {
  aks_diagnostic_categories = toset([
    for category in data.azurerm_monitor_diagnostic_categories.aks.log_category_types : category
    if contains(["kube-apiserver", "kube-audit-admin", "cluster-autoscaler"], category)
  ])
}

resource "azurerm_monitor_diagnostic_setting" "aks_control_plane" {
  name                       = "${local.aks_name}-control-plane"
  target_resource_id         = module.aks.cluster_id
  log_analytics_workspace_id = module.monitoring.workspace_id

  dynamic "enabled_log" {
    for_each = local.aks_diagnostic_categories
    content {
      category = enabled_log.value
    }
  }
}

resource "azurerm_monitor_action_group" "alerts" {
  count               = var.monitor_alert_email == "" ? 0 : 1
  name                = "${local.name_prefix}-alerts"
  resource_group_name = azurerm_resource_group.this.name
  short_name          = "MedConn${substr(var.environment, 0, 3)}"
  location            = "global"
  tags                = local.common_tags

  email_receiver {
    name                    = "operations"
    email_address           = var.monitor_alert_email
    use_common_alert_schema = true
  }
}

resource "azurerm_monitor_metric_alert" "aks_cpu" {
  name                = "${local.aks_name}-cpu-high"
  resource_group_name = azurerm_resource_group.this.name
  scopes              = [module.aks.cluster_id]
  description         = "AKS node CPU averages above 85% for 15 minutes."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"
  enabled             = true
  tags                = local.common_tags

  criteria {
    metric_namespace       = "Microsoft.ContainerService/managedClusters"
    metric_name            = "node_cpu_usage_percentage"
    aggregation            = "Average"
    operator               = "GreaterThan"
    threshold              = 85
    skip_metric_validation = true
  }

  dynamic "action" {
    for_each = var.monitor_alert_email == "" ? [] : [1]
    content {
      action_group_id = azurerm_monitor_action_group.alerts[0].id
    }
  }
}

resource "azurerm_monitor_metric_alert" "aks_memory" {
  name                = "${local.aks_name}-memory-high"
  resource_group_name = azurerm_resource_group.this.name
  scopes              = [module.aks.cluster_id]
  description         = "AKS node working set memory averages above 90% for 15 minutes."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"
  enabled             = true
  tags                = local.common_tags

  criteria {
    metric_namespace       = "Microsoft.ContainerService/managedClusters"
    metric_name            = "node_memory_working_set_percentage"
    aggregation            = "Average"
    operator               = "GreaterThan"
    threshold              = 90
    skip_metric_validation = true
  }

  dynamic "action" {
    for_each = var.monitor_alert_email == "" ? [] : [1]
    content {
      action_group_id = azurerm_monitor_action_group.alerts[0].id
    }
  }
}

resource "azurerm_monitor_metric_alert" "mysql_cpu" {
  name                = "${local.mysql_name}-cpu-high"
  resource_group_name = azurerm_resource_group.this.name
  scopes              = [module.database.mysql_server_id]
  description         = "MySQL host CPU averages above 85% for 15 minutes."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"
  enabled             = true
  tags                = local.common_tags

  criteria {
    metric_namespace       = "Microsoft.DBforMySQL/flexibleServers"
    metric_name            = "cpu_percent"
    aggregation            = "Average"
    operator               = "GreaterThan"
    threshold              = 85
    skip_metric_validation = true
  }

  dynamic "action" {
    for_each = var.monitor_alert_email == "" ? [] : [1]
    content {
      action_group_id = azurerm_monitor_action_group.alerts[0].id
    }
  }
}

resource "azurerm_monitor_metric_alert" "mysql_storage" {
  name                = "${local.mysql_name}-storage-high"
  resource_group_name = azurerm_resource_group.this.name
  scopes              = [module.database.mysql_server_id]
  description         = "MySQL data storage usage averages above 85%."
  severity            = 1
  frequency           = "PT5M"
  window_size         = "PT15M"
  enabled             = true
  tags                = local.common_tags

  criteria {
    metric_namespace       = "Microsoft.DBforMySQL/flexibleServers"
    metric_name            = "storage_percent"
    aggregation            = "Average"
    operator               = "GreaterThan"
    threshold              = 85
    skip_metric_validation = true
  }

  dynamic "action" {
    for_each = var.monitor_alert_email == "" ? [] : [1]
    content {
      action_group_id = azurerm_monitor_action_group.alerts[0].id
    }
  }
}
