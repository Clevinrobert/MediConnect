#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TF_DIR="${ROOT}/terraform"

: "${ENVIRONMENT:?Set ENVIRONMENT to dev, staging, or prod}"
: "${IMAGE_TAG:?Set IMAGE_TAG to the Azure DevOps build ID}"
: "${TF_STATE_RG:?Set TF_STATE_RG}"
: "${TF_STATE_SA:?Set TF_STATE_SA}"
: "${TF_STATE_CONTAINER:?Set TF_STATE_CONTAINER}"
: "${TF_STATE_KEY:?Set TF_STATE_KEY}"
: "${TF_VERSION:?Set TF_VERSION}"

TERRAFORM_ZIP="terraform_${TF_VERSION}_linux_amd64.zip"
curl -fsSLo "${TERRAFORM_ZIP}" "https://releases.hashicorp.com/terraform/${TF_VERSION}/${TERRAFORM_ZIP}"
curl -fsSLo terraform_SHA256SUMS "https://releases.hashicorp.com/terraform/${TF_VERSION}/terraform_${TF_VERSION}_SHA256SUMS"
EXPECTED_SHA="$(awk -v file="${TERRAFORM_ZIP}" '$2 == file {print $1}' terraform_SHA256SUMS)"
test -n "${EXPECTED_SHA}"
printf '%s  %s\n' "${EXPECTED_SHA}" "${TERRAFORM_ZIP}" | sha256sum -c -
mkdir -p "$HOME/.local/bin"
unzip -oq "${TERRAFORM_ZIP}" -d "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$PATH"

cat > "${TF_DIR}/ci-backend.tf" <<'BACKEND'
terraform {
  backend "azurerm" {}
}
BACKEND
trap 'rm -f "${TF_DIR}/ci-backend.tf" "${TF_DIR}/tfplan"' EXIT

terraform -chdir="${TF_DIR}" init -input=false \
  -backend-config="resource_group_name=${TF_STATE_RG}" \
  -backend-config="storage_account_name=${TF_STATE_SA}" \
  -backend-config="container_name=${TF_STATE_CONTAINER}" \
  -backend-config="key=${TF_STATE_KEY}" \
  -backend-config="use_azuread_auth=true"

EXTRA_VARS=()
if [[ -n "${NAME_SUFFIX:-}" ]]; then EXTRA_VARS+=(-var="name_suffix=${NAME_SUFFIX}"); fi
if [[ -n "${MONITOR_ALERT_EMAIL:-}" ]]; then EXTRA_VARS+=(-var="monitor_alert_email=${MONITOR_ALERT_EMAIL}"); fi
VAR_FILE="environments/${ENVIRONMENT}.tfvars"
DEPLOY_WORKLOADS=false
if terraform -chdir="${TF_DIR}" state list | grep -q '^module\.k8s_app\[0\]\.'; then
  DEPLOY_WORKLOADS=true
  CURRENT_IMAGE_TAG="$(terraform -chdir="${TF_DIR}" output -raw image_tag)"
  EXTRA_VARS+=(-var="image_tag=${CURRENT_IMAGE_TAG}")
fi

terraform -chdir="${TF_DIR}" plan -input=false -no-color -out=tfplan \
  -var-file="${VAR_FILE}" -var="environment=${ENVIRONMENT}" \
  -var="deploy_k8s_workloads=${DEPLOY_WORKLOADS}" "${EXTRA_VARS[@]}"
terraform -chdir="${TF_DIR}" apply -input=false -auto-approve tfplan

IMAGE_TAG="${IMAGE_TAG}" bash "${TF_DIR}/scripts/build_and_push_images.sh"

terraform -chdir="${TF_DIR}" plan -input=false -no-color -out=tfplan \
  -var-file="${VAR_FILE}" -var="environment=${ENVIRONMENT}" \
  -var="image_tag=${IMAGE_TAG}" -var="deploy_k8s_workloads=true" "${EXTRA_VARS[@]}"
terraform -chdir="${TF_DIR}" apply -input=false -auto-approve tfplan

RESOURCE_GROUP="$(terraform -chdir="${TF_DIR}" output -raw resource_group_name)"
AKS_NAME="$(terraform -chdir="${TF_DIR}" output -raw aks_cluster_name)"
az aks install-cli
az aks get-credentials --resource-group "${RESOURCE_GROUP}" --name "${AKS_NAME}" --overwrite-existing

if [[ "${RUN_DB_MIGRATIONS,,}" == "true" ]]; then
  python3 "${TF_DIR}/scripts/init_databases.py" --seed-roles
  kubectl rollout restart deployment -n mediconnect
fi

for deployment in identity-service patient-provider-service appointment-service clinical-service notification-service telehealth-service billing-service frontend-portal; do
  kubectl rollout status "deployment/${deployment}" -n mediconnect --timeout=300s
done
kubectl get pods,svc,ingress -n mediconnect
