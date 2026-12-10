variable "name" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "mysql_version" {
  type    = string
  default = "8.4"
}

variable "sku_name" {
  type    = string
  default = "B_Standard_B2s"
}

variable "storage_gb" {
  type    = number
  default = 32
}

variable "backup_retention_days" {
  type    = number
  default = 7
}

variable "geo_redundant_backup" {
  type    = bool
  default = false
}

variable "high_availability_mode" {
  type    = string
  default = "Disabled"
}

variable "administrator_login" {
  type = string
}

variable "administrator_password" {
  type      = string
  sensitive = true
}

variable "enable_private_mysql" {
  type    = bool
  default = true
}

variable "delegated_subnet_id" {
  type    = string
  default = null
}

variable "private_dns_zone_id" {
  type    = string
  default = null
}

variable "allowed_cidrs" {
  type    = list(string)
  default = []
}

variable "databases" {
  description = "Map of logical database keys to MySQL database names."
  type        = map(string)
}

variable "tags" {
  type    = map(string)
  default = {}
}
