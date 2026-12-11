#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TERRAFORM_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${TERRAFORM_DIR}/.." && pwd)"

USE_CLOUD_BUILD="${USE_CLOUD_BUILD:-false}"
IMAGE_TAG="${IMAGE_TAG:-$(terraform -chdir="${TERRAFORM_DIR}" output -raw image_tag)}"
ACR_NAME="$(terraform -chdir="${TERRAFORM_DIR}" output -raw acr_name)"
ACR_LOGIN_SERVER="$(terraform -chdir="${TERRAFORM_DIR}" output -raw acr_login_server)"

if [[ "${USE_CLOUD_BUILD}" != "true" ]]; then
  echo "Logging into ACR ${ACR_NAME} (${ACR_LOGIN_SERVER})..."
  az acr login --name "${ACR_NAME}"
fi

declare -a SERVICES=(
  "identity-service|services/identity-service|services/identity-service/Dockerfile"
  "patient-provider-service|services/patient-provider-service|services/patient-provider-service/Dockerfile"
  "appointment-service|services/appointment-service|services/appointment-service/Dockerfile"
  "clinical-service|services/clinical-service|services/clinical-service/Dockerfile"
  "notification-service|services/notification-service|services/notification-service/Dockerfile"
  "telehealth-service|services/telehealth-service|services/telehealth-service/Dockerfile"
  "billing-service|services/billing-service|services/billing-service/Dockerfile"
  "frontend-portal|MediConnect-main|MediConnect-main/Dockerfile.frontend"
)

for entry in "${SERVICES[@]}"; do
  IFS='|' read -r name ctx dockerfile <<< "${entry}"
  image_ref="${ACR_LOGIN_SERVER}/${name}:${IMAGE_TAG}"
  echo "==> Building ${name} -> ${image_ref}"
  if [[ "${USE_CLOUD_BUILD}" == "true" ]]; then
    az acr build --registry "${ACR_NAME}" --image "${name}:${IMAGE_TAG}" \
      --file "${REPO_ROOT}/${dockerfile}" "${REPO_ROOT}/${ctx}"
  else
    docker build --platform linux/amd64 -t "${image_ref}" \
      -f "${REPO_ROOT}/${dockerfile}" "${REPO_ROOT}/${ctx}"
    docker push "${image_ref}"
  fi
done

echo "All 8 MediConnect images pushed to ${ACR_LOGIN_SERVER} (tag: ${IMAGE_TAG})."
