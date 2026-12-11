variable "name" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "purge_protection_enabled" {
  type    = bool
  default = false
}

variable "secrets" {
  description = "Map of secret names to values to store in Azure Key Vault."
  type        = map(string)
  sensitive   = true
}

variable "tags" {
  type    = map(string)
  default = {}
}
