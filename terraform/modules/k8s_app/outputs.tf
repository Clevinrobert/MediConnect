output "namespace" {
  value = kubernetes_namespace_v1.mediconnect.metadata[0].name
}

output "ingress_load_balancer_ip" {
  value = try(kubernetes_ingress_v1.frontend.status[0].load_balancer[0].ingress[0].ip, null)
}
