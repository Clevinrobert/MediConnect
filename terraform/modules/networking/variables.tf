variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "vnet_name" {
  type = string
}

variable "vnet_cidr" {
  type = string
}

variable "aks_subnet_cidr" {
  type = string
}

variable "mysql_subnet_cidr" {
  type = string
}

variable "private_endpoints_subnet_cidr" {
  type = string
}

variable "enable_private_mysql" {
  type    = bool
  default = true
}

variable "tags" {
  type    = map(string)
  default = {}
}
