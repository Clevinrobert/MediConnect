locals {
  ca_path = "/etc/ssl/certs/ca-certificates.crt"

  db_urls = {
    for k in ["appointment", "clinical", "telehealth", "billing"] :
    k => "mysql+pymysql://${var.db_users[k]}:${urlencode(var.db_passwords[k])}@${var.mysql_fqdn}:3306/${var.databases[k]}?charset=utf8mb4&ssl_ca=${local.ca_path}"
  }

  services = {
    identity-service = {
      port           = 8001
      tier           = "backend"
      probe_path     = "/health"
      readiness_path = "/health/ready"
      cpu_req        = "100m"
      mem_req        = "192Mi"
      cpu_lim        = "300m"
      mem_lim        = "384Mi"
      volume_mount   = null
      static_env = {
        SERVICE_HOST = "0.0.0.0"
        SERVICE_PORT = "8001"
      }
      config_env = {
        DB_NAME = "DB_NAME_IDENTITY"
      }
      secret_env = {
        DB_USER           = "IDENTITY_DB_USER"
        DB_PASSWORD       = "IDENTITY_DB_PASSWORD"
        DJANGO_SECRET_KEY = "DJANGO_SECRET_KEY"
      }
    }
    patient-provider-service = {
      port           = 8002
      tier           = "backend"
      probe_path     = "/health"
      readiness_path = "/health/ready"
      cpu_req        = "100m"
      mem_req        = "192Mi"
      cpu_lim        = "300m"
      mem_lim        = "384Mi"
      volume_mount   = null
      static_env = {
        SERVICE_HOST = "0.0.0.0"
        SERVICE_PORT = "8002"
      }
      config_env = {
        DB_NAME = "DB_NAME_PATIENT_PROVIDER"
      }
      secret_env = {
        DB_USER           = "PATIENT_PROVIDER_DB_USER"
        DB_PASSWORD       = "PATIENT_PROVIDER_DB_PASSWORD"
        DJANGO_SECRET_KEY = "DJANGO_SECRET_KEY"
      }
    }
    appointment-service = {
      port           = 8003
      tier           = "backend"
      probe_path     = "/health"
      readiness_path = "/ready"
      cpu_req        = "150m"
      mem_req        = "256Mi"
      cpu_lim        = "500m"
      mem_lim        = "512Mi"
      volume_mount   = null
      static_env = {
        SERVICE_HOST = "0.0.0.0"
        SERVICE_PORT = "8003"
      }
      config_env = {
        DB_NAME = "DB_NAME_APPOINTMENT"
      }
      secret_env = {
        APPOINTMENT_DATABASE_URL = "APPOINTMENT_DATABASE_URL"
        DATABASE_URL             = "APPOINTMENT_DATABASE_URL"
        DB_USER                  = "APPOINTMENT_DB_USER"
        DB_PASSWORD              = "APPOINTMENT_DB_PASSWORD"
        DJANGO_SECRET_KEY        = "DJANGO_SECRET_KEY"
        INTERNAL_SERVICE_KEY     = "INTERNAL_SERVICE_KEY"
      }
    }
    clinical-service = {
      port           = 8004
      tier           = "backend"
      probe_path     = "/health"
      readiness_path = "/ready"
      cpu_req        = "150m"
      mem_req        = "256Mi"
      cpu_lim        = "500m"
      mem_lim        = "512Mi"
      volume_mount = {
        name       = "clinical-documents"
        claim_name = kubernetes_persistent_volume_claim_v1.clinical_documents.metadata[0].name
        mount_path = "/app/protected_documents"
      }
      static_env = {
        SERVICE_HOST              = "0.0.0.0"
        SERVICE_PORT              = "8004"
        MEDICONNECT_DOCUMENT_ROOT = "/app/protected_documents/prescriptions"
      }
      config_env = {
        DB_NAME = "DB_NAME_CLINICAL"
      }
      secret_env = {
        CLINICAL_DATABASE_URL = "CLINICAL_DATABASE_URL"
        DATABASE_URL          = "CLINICAL_DATABASE_URL"
        DB_USER               = "CLINICAL_DB_USER"
        DB_PASSWORD           = "CLINICAL_DB_PASSWORD"
        DJANGO_SECRET_KEY     = "DJANGO_SECRET_KEY"
      }
    }
    notification-service = {
      port           = 8005
      tier           = "backend"
      probe_path     = "/health"
      readiness_path = "/ready"
      cpu_req        = "100m"
      mem_req        = "192Mi"
      cpu_lim        = "300m"
      mem_lim        = "384Mi"
      volume_mount   = null
      static_env = {
        SERVICE_HOST     = "0.0.0.0"
        PORT             = "8005"
        SERVICE_PORT     = "8005"
        EMAIL_BACKEND    = "mock"
        SMS_BACKEND      = "mock"
        WHATSAPP_BACKEND = "mock"
      }
      config_env = {
        DB_NAME = "DB_NAME_NOTIFICATION"
      }
      secret_env = {
        DB_USER              = "NOTIFICATION_DB_USER"
        DB_PASSWORD          = "NOTIFICATION_DB_PASSWORD"
        DJANGO_SECRET_KEY    = "DJANGO_SECRET_KEY"
        INTERNAL_SERVICE_KEY = "INTERNAL_SERVICE_KEY"
      }
    }
    telehealth-service = {
      port           = 8006
      tier           = "backend"
      probe_path     = "/health"
      readiness_path = "/ready"
      cpu_req        = "100m"
      mem_req        = "192Mi"
      cpu_lim        = "300m"
      mem_lim        = "384Mi"
      volume_mount   = null
      static_env = {
        SERVICE_HOST     = "0.0.0.0"
        PORT             = "8006"
        SERVICE_PORT     = "8006"
        MEETING_PROVIDER = "mock"
      }
      config_env = {
        DB_NAME = "DB_NAME_TELEHEALTH"
      }
      secret_env = {
        DB_USER              = "TELEHEALTH_DB_USER"
        DB_PASSWORD          = "TELEHEALTH_DB_PASSWORD"
        DJANGO_SECRET_KEY    = "DJANGO_SECRET_KEY"
        INTERNAL_SERVICE_KEY = "INTERNAL_SERVICE_KEY"
      }
    }
    billing-service = {
      port           = 8007
      tier           = "backend"
      probe_path     = "/health"
      readiness_path = "/health/ready"
      cpu_req        = "100m"
      mem_req        = "192Mi"
      cpu_lim        = "300m"
      mem_lim        = "384Mi"
      volume_mount   = null
      static_env = {
        SERVICE_HOST     = "0.0.0.0"
        PORT             = "8007"
        SERVICE_PORT     = "8007"
        PAYMENT_PROVIDER = "mock"
      }
      config_env = {}
      secret_env = {
        DATABASE_URL         = "BILLING_DATABASE_URL"
        JWT_SECRET_KEY       = "JWT_SECRET_KEY"
        INTERNAL_SERVICE_KEY = "INTERNAL_SERVICE_KEY"
      }
    }
    frontend-portal = {
      port           = 8080
      tier           = "frontend"
      probe_path     = "/login/"
      readiness_path = "/login/"
      cpu_req        = "200m"
      mem_req        = "384Mi"
      cpu_lim        = "500m"
      mem_lim        = "768Mi"
      volume_mount = {
        name       = "frontend-media"
        claim_name = kubernetes_persistent_volume_claim_v1.frontend_media.metadata[0].name
        mount_path = "/app/storage"
      }
      static_env = {
        SERVICE_HOST                 = "0.0.0.0"
        PORT                         = "8080"
        SERVICE_PORT                 = "8080"
        DJANGO_SESSION_COOKIE_SECURE = var.enable_tls ? "True" : "False"
        DJANGO_CSRF_COOKIE_SECURE    = var.enable_tls ? "True" : "False"
      }
      config_env = {
        DB_NAME = "DB_NAME_FRONTEND"
      }
      secret_env = {
        DB_USER              = "FRONTEND_DB_USER"
        DB_PASSWORD          = "FRONTEND_DB_PASSWORD"
        DJANGO_SECRET_KEY    = "DJANGO_SECRET_KEY"
        INTERNAL_SERVICE_KEY = "INTERNAL_SERVICE_KEY"
        JWT_SECRET_KEY       = "JWT_SECRET_KEY"
      }
    }
  }
}

resource "kubernetes_namespace_v1" "mediconnect" {
  metadata {
    name = var.namespace
    labels = {
      "app.kubernetes.io/name"    = "mediconnect"
      "app.kubernetes.io/part-of" = "mediconnect-healthcare-system"
    }
  }
}

resource "helm_release" "ingress_nginx" {
  count = var.install_ingress_controller ? 1 : 0

  name             = "ingress-nginx"
  repository       = "https://kubernetes.github.io/ingress-nginx"
  chart            = "ingress-nginx"
  version          = "4.11.3"
  namespace        = "ingress-nginx"
  create_namespace = true
  wait             = true
  timeout          = 600

  set {
    name  = "controller.service.annotations.service\\.beta\\.kubernetes\\.io/azure-load-balancer-health-probe-request-path"
    value = "/healthz"
  }
}

resource "kubernetes_secret_v1" "azure_storage" {
  metadata {
    name      = "mediconnect-azure-storage-secret"
    namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
  }

  data = {
    azurestorageaccountname = var.storage_account_name
    azurestorageaccountkey  = var.storage_account_key
  }

  type = "Opaque"
}

resource "kubernetes_persistent_volume_v1" "clinical_documents" {
  metadata {
    name = "mediconnect-documents-pv"
  }

  spec {
    capacity = {
      storage = "${var.clinical_documents_quota_gb}Gi"
    }
    access_modes                     = ["ReadWriteMany"]
    persistent_volume_reclaim_policy = "Retain"
    storage_class_name               = "azurefile-csi"
    mount_options = [
      "dir_mode=0775",
      "file_mode=0775",
      "uid=10001",
      "gid=10001",
      "mfsymlinks",
      "cache=strict",
      "nosharesock"
    ]

    persistent_volume_source {
      csi {
        driver        = "file.csi.azure.com"
        volume_handle = "${var.storage_account_name}#${var.clinical_documents_share_name}"
        volume_attributes = {
          shareName = var.clinical_documents_share_name
        }
        node_stage_secret_ref {
          name      = kubernetes_secret_v1.azure_storage.metadata[0].name
          namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
        }
      }
    }
  }
}

resource "kubernetes_persistent_volume_claim_v1" "clinical_documents" {
  metadata {
    name      = "mediconnect-documents-pvc"
    namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
  }

  spec {
    access_modes       = ["ReadWriteMany"]
    storage_class_name = "azurefile-csi"
    volume_name        = kubernetes_persistent_volume_v1.clinical_documents.metadata[0].name

    resources {
      requests = {
        storage = "${var.clinical_documents_quota_gb}Gi"
      }
    }
  }
}

resource "kubernetes_persistent_volume_v1" "frontend_media" {
  metadata {
    name = "mediconnect-media-pv"
  }

  spec {
    capacity = {
      storage = "${var.frontend_media_quota_gb}Gi"
    }
    access_modes                     = ["ReadWriteMany"]
    persistent_volume_reclaim_policy = "Retain"
    storage_class_name               = "azurefile-csi"
    mount_options = [
      "dir_mode=0775",
      "file_mode=0775",
      "uid=10001",
      "gid=10001",
      "mfsymlinks",
      "cache=strict",
      "nosharesock"
    ]

    persistent_volume_source {
      csi {
        driver        = "file.csi.azure.com"
        volume_handle = "${var.storage_account_name}#${var.frontend_media_share_name}"
        volume_attributes = {
          shareName = var.frontend_media_share_name
        }
        node_stage_secret_ref {
          name      = kubernetes_secret_v1.azure_storage.metadata[0].name
          namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
        }
      }
    }
  }
}

resource "kubernetes_persistent_volume_claim_v1" "frontend_media" {
  metadata {
    name      = "mediconnect-media-pvc"
    namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
  }

  spec {
    access_modes       = ["ReadWriteMany"]
    storage_class_name = "azurefile-csi"
    volume_name        = kubernetes_persistent_volume_v1.frontend_media.metadata[0].name

    resources {
      requests = {
        storage = "${var.frontend_media_quota_gb}Gi"
      }
    }
  }
}

resource "kubernetes_config_map_v1" "global" {
  metadata {
    name      = "mediconnect-global-config"
    namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
    labels = {
      "app.kubernetes.io/name"    = "mediconnect"
      "app.kubernetes.io/part-of" = "mediconnect-healthcare-system"
    }
  }

  data = {
    ENVIRONMENT         = "production"
    DEBUG               = "False"
    DJANGO_DEBUG        = "False"
    USE_SQLITE_FALLBACK = "False"

    DB_HOST            = var.mysql_fqdn
    DB_PORT            = "3306"
    DB_SSL_REQUIRED    = "true"
    DB_SSL_CA          = local.ca_path
    DB_CONNECT_TIMEOUT = "10"
    DB_POOL_SIZE       = "10"
    DB_MAX_OVERFLOW    = "20"
    DB_POOL_TIMEOUT    = "30"
    DB_POOL_RECYCLE    = "1800"

    DB_NAME_IDENTITY         = var.databases["identity"]
    DB_NAME_PATIENT_PROVIDER = var.databases["patient_provider"]
    DB_NAME_APPOINTMENT      = var.databases["appointment"]
    DB_NAME_CLINICAL         = var.databases["clinical"]
    DB_NAME_NOTIFICATION     = var.databases["notification"]
    DB_NAME_TELEHEALTH       = var.databases["telehealth"]
    DB_NAME_BILLING          = var.databases["billing"]
    DB_NAME_FRONTEND         = var.databases["frontend"]

    IDENTITY_SERVICE_URL         = "http://identity-service.${var.namespace}.svc.cluster.local:8001"
    PATIENT_PROVIDER_SERVICE_URL = "http://patient-provider-service.${var.namespace}.svc.cluster.local:8002"
    APPOINTMENT_SERVICE_URL      = "http://appointment-service.${var.namespace}.svc.cluster.local:8003"
    CLINICAL_SERVICE_URL         = "http://clinical-service.${var.namespace}.svc.cluster.local:8004"
    NOTIFICATION_SERVICE_URL     = "http://notification-service.${var.namespace}.svc.cluster.local:8005"
    TELEHEALTH_SERVICE_URL       = "http://telehealth-service.${var.namespace}.svc.cluster.local:8006"
    BILLING_SERVICE_URL          = "http://billing-service.${var.namespace}.svc.cluster.local:8007"
    FRONTEND_PORTAL_URL          = "http://frontend-portal.${var.namespace}.svc.cluster.local:8080"

    DJANGO_ALLOWED_HOSTS        = var.django_allowed_hosts
    DJANGO_CSRF_TRUSTED_ORIGINS = var.django_csrf_trusted_origins
  }
}

resource "kubernetes_secret_v1" "app_secrets" {
  metadata {
    name      = "mediconnect-secrets"
    namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
    labels = {
      "app.kubernetes.io/name"    = "mediconnect"
      "app.kubernetes.io/part-of" = "mediconnect-healthcare-system"
    }
  }

  type = "Opaque"

  data = {
    DJANGO_SECRET_KEY    = var.django_secret_key
    JWT_SECRET_KEY       = var.django_secret_key
    INTERNAL_SERVICE_KEY = var.internal_service_key

    IDENTITY_DB_USER             = var.db_users["identity"]
    IDENTITY_DB_PASSWORD         = var.db_passwords["identity"]
    PATIENT_PROVIDER_DB_USER     = var.db_users["patient_provider"]
    PATIENT_PROVIDER_DB_PASSWORD = var.db_passwords["patient_provider"]
    APPOINTMENT_DB_USER          = var.db_users["appointment"]
    APPOINTMENT_DB_PASSWORD      = var.db_passwords["appointment"]
    CLINICAL_DB_USER             = var.db_users["clinical"]
    CLINICAL_DB_PASSWORD         = var.db_passwords["clinical"]
    NOTIFICATION_DB_USER         = var.db_users["notification"]
    NOTIFICATION_DB_PASSWORD     = var.db_passwords["notification"]
    TELEHEALTH_DB_USER           = var.db_users["telehealth"]
    TELEHEALTH_DB_PASSWORD       = var.db_passwords["telehealth"]
    BILLING_DB_USER              = var.db_users["billing"]
    BILLING_DB_PASSWORD          = var.db_passwords["billing"]
    FRONTEND_DB_USER             = var.db_users["frontend"]
    FRONTEND_DB_PASSWORD         = var.db_passwords["frontend"]

    DB_USER     = var.mysql_admin_username
    DB_PASSWORD = var.mysql_admin_password

    APPOINTMENT_DATABASE_URL = local.db_urls["appointment"]
    CLINICAL_DATABASE_URL    = local.db_urls["clinical"]
    TELEHEALTH_DATABASE_URL  = local.db_urls["telehealth"]
    BILLING_DATABASE_URL     = local.db_urls["billing"]
  }
}

resource "kubernetes_deployment_v1" "services" {
  for_each = local.services

  metadata {
    name      = each.key
    namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
    labels = {
      app  = each.key
      tier = each.value.tier
    }
  }

  spec {
    replicas = lookup(var.service_replicas, each.key, 1)

    selector {
      match_labels = {
        app = each.key
      }
    }

    template {
      metadata {
        labels = {
          app  = each.key
          tier = each.value.tier
        }
      }

      spec {
        termination_grace_period_seconds = 30

        container {
          name              = each.key
          image             = "${var.acr_login_server}/${each.key}:${var.image_tag}"
          image_pull_policy = "Always"

          port {
            name           = "http"
            container_port = each.value.port
            protocol       = "TCP"
          }

          env_from {
            config_map_ref {
              name = kubernetes_config_map_v1.global.metadata[0].name
            }
          }

          dynamic "env" {
            for_each = each.value.static_env
            content {
              name  = env.key
              value = env.value
            }
          }

          dynamic "env" {
            for_each = each.value.config_env
            content {
              name = env.key
              value_from {
                config_map_key_ref {
                  name = kubernetes_config_map_v1.global.metadata[0].name
                  key  = env.value
                }
              }
            }
          }

          dynamic "env" {
            for_each = each.value.secret_env
            content {
              name = env.key
              value_from {
                secret_key_ref {
                  name = kubernetes_secret_v1.app_secrets.metadata[0].name
                  key  = env.value
                }
              }
            }
          }

          resources {
            requests = {
              cpu    = each.value.cpu_req
              memory = each.value.mem_req
            }
            limits = {
              cpu    = each.value.cpu_lim
              memory = each.value.mem_lim
            }
          }

          startup_probe {
            http_get {
              path = each.value.probe_path
              port = each.value.port
            }
            initial_delay_seconds = 5
            period_seconds        = 5
            timeout_seconds       = 3
            failure_threshold     = 12
          }

          liveness_probe {
            http_get {
              path = each.value.probe_path
              port = each.value.port
            }
            initial_delay_seconds = 20
            period_seconds        = 20
            timeout_seconds       = 3
            failure_threshold     = 3
          }

          readiness_probe {
            http_get {
              path = each.value.readiness_path
              port = each.value.port
            }
            initial_delay_seconds = 10
            period_seconds        = 10
            timeout_seconds       = 3
            failure_threshold     = 3
          }

          dynamic "volume_mount" {
            for_each = each.value.volume_mount != null ? [each.value.volume_mount] : []
            content {
              name       = volume_mount.value.name
              mount_path = volume_mount.value.mount_path
            }
          }
        }

        dynamic "volume" {
          for_each = each.value.volume_mount != null ? [each.value.volume_mount] : []
          content {
            name = volume.value.name
            persistent_volume_claim {
              claim_name = volume.value.claim_name
            }
          }
        }
      }
    }
  }
}

resource "kubernetes_service_v1" "services" {
  for_each = local.services

  metadata {
    name      = each.key
    namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
    labels = {
      app = each.key
    }
  }

  spec {
    type = "ClusterIP"

    port {
      name        = "http"
      port        = each.value.port
      target_port = each.value.port
      protocol    = "TCP"
    }

    selector = {
      app = each.key
    }
  }
}

resource "kubernetes_ingress_v1" "frontend" {
  metadata {
    name      = "mediconnect-ingress"
    namespace = kubernetes_namespace_v1.mediconnect.metadata[0].name
    annotations = {
      "nginx.ingress.kubernetes.io/proxy-body-size" = "20m"
    }
  }

  spec {
    ingress_class_name = "nginx"

    rule {
      host = var.ingress_host != "" ? var.ingress_host : null

      http {
        path {
          path      = "/"
          path_type = "Prefix"

          backend {
            service {
              name = kubernetes_service_v1.services["frontend-portal"].metadata[0].name
              port {
                number = 8080
              }
            }
          }
        }
      }
    }

    dynamic "tls" {
      for_each = var.enable_tls && var.ingress_host != "" ? [1] : []
      content {
        hosts       = [var.ingress_host]
        secret_name = var.tls_secret_name
      }
    }
  }

  depends_on = [helm_release.ingress_nginx]
}
