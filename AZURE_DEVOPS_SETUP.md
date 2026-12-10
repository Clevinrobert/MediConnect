# Azure DevOps pipeline setup

The root [azure-pipelines.yml](azure-pipelines.yml) runs CI on `feature/*`, `codex/*`, `develop`, `main`, `releases/*`, and pull requests targeting `feature/*`, `codex/*`, `develop`, or `main`. CI validates Terraform, runs the Python service and Django portal checks, and builds all eight Docker images without pushing them.

Azure deployment is opt-in when queueing a run. Set `targetEnvironment` to `dev`, `staging`, or `prod`; the default `none` runs CI only. Deployments are constrained to these branches:

| Environment | Branch |
| --- | --- |
| `dev` | `develop` |
| `staging` | `releases/*` |
| `prod` | `main` |

Feature branches run CI only. Deployment stages are limited to the environment and branch mapping above.

The deployment flow applies core infrastructure with Kubernetes workloads disabled, builds and pushes the eight images under the immutable Azure DevOps build ID tag, then enables workloads through Terraform and checks each AKS rollout. Database provisioning and migrations run by default; the `runDbMigrations` parameter can disable that step.

## One-time Azure setup

1. Create the Terraform state resource group, Storage Account, and blob container before running the pipeline. Enable blob versioning or soft delete for recovery. Use a different state key for each environment.
2. Create an Azure Resource Manager service connection named `mediconnect-azure` (or enter its exact name in the `azureServiceConnection` pipeline parameter when queueing a deployment). The service connection is referenced at compile time, so do not configure it as a variable-group value. Authorize this pipeline to use the connection when Azure DevOps prompts. Workload identity federation is recommended. Grant it `Contributor` and `User Access Administrator` on the subscription or target scope so Terraform can create resources and role assignments. Grant `Storage Blob Data Contributor` on the state Storage Account. Grant `AcrPush` on the target registry if the deployment identity does not inherit it from its broader scope.
3. Create these variable groups in Azure DevOps Library:
   - `mediconnect-azure-dev`
   - `mediconnect-azure-staging`
   - `mediconnect-azure-prod`

   Each group must define:

   | Variable | Value |
   | --- | --- |
   | `TF_STATE_RG` | State Storage Account resource group |
   | `TF_STATE_SA` | State Storage Account name |
   | `TF_STATE_CONTAINER` | Blob container name, for example `tfstate` |
   | `TF_STATE_KEY` | Environment-specific state blob key, for example `mediconnect-dev.tfstate` |
   | `NAME_SUFFIX` | Optional fixed 3–8 character lowercase alphanumeric resource suffix |
   | `MONITOR_ALERT_EMAIL` | Optional operations email for Azure Monitor alert notifications |

   Authorize the pipeline to use each group. Keep secrets and credentials in the service connection or secret variables; do not put them in Terraform variable files.
4. Create Azure DevOps Environments named `mediconnect-dev`, `mediconnect-staging`, and `mediconnect-prod`. Configure the approval/check policies you require; at minimum, add a manual approval check to `mediconnect-prod`. The pipeline waits at the selected environment before Terraform changes are applied.
5. Create and run the pipeline from the repository root. For a deployment, queue the run with the environment parameter that matches the branch. Pull requests and scheduled/automatic branch runs use the default `none` and cannot deploy.

The pipeline creates a temporary `azurerm` backend declaration at runtime and removes it at the end of each Terraform step. This lets local Terraform usage continue to use the optional backend setup documented in [terraform/README.md](terraform/README.md).
