variable "namespace" {
  type = string
}

variable "acr_login_server" {
  type = string
}

variable "image_tag" {
  type = string
}

variable "mysql_fqdn" {
  type = string
}

variable "databases" {
  type = map(string)
}

variable "db_users" {
  type = map(string)
}

variable "db_passwords" {
  type      = map(string)
  sensitive = true
}

variable "mysql_admin_username" {
  type = string
}

variable "mysql_admin_password" {
  type      = string
  sensitive = true
}

variable "django_secret_key" {
  type      = string
  sensitive = true
}

variable "internal_service_key" {
  type      = string
  sensitive = true
}

variable "storage_account_name" {
  type = string
}

variable "storage_account_key" {
  type      = string
  sensitive = true
}

variable "clinical_documents_share_name" {
  type = string
}

variable "frontend_media_share_name" {
  type = string
}

variable "clinical_documents_quota_gb" {
  type = number
}

variable "frontend_media_quota_gb" {
  type = number
}

variable "install_ingress_controller" {
  type    = bool
  default = true
}

variable "ingress_host" {
  type    = string
  default = ""
}

variable "enable_tls" {
  type    = bool
  default = false
}

variable "tls_secret_name" {
  type    = string
  default = "mediconnect-tls-secret"
}

variable "django_allowed_hosts" {
  type    = string
  default = "*"
}

variable "django_csrf_trusted_origins" {
  type    = string
  default = "http://localhost:8080,http://127.0.0.1:8080"
}

variable "service_replicas" {
  type = map(number)
}
