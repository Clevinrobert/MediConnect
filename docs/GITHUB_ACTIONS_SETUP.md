# GitHub Actions CI/CD

The `MediConnect CI/CD` workflow runs on pushes and pull requests. Terraform validation, the seven service test suites, the Django portal checks, and all eight Docker image builds run as independent jobs. A normal push or pull request only runs CI.

## Run the workflow

1. Open the repository on GitHub and select **Actions**.
2. Select **MediConnect CI/CD**.
3. Select **Run workflow**. Choose `none` for CI only, or choose a deployment environment.
4. A deployment can run only from its matching branch: `develop` for dev, `releases/*` for staging, or `main` for prod.

## Configure Azure deployment

Azure deployment uses GitHub OIDC. No Azure client secret is stored in the repository. Before selecting a deployment target:

1. Create GitHub environments named `mediconnect-dev`, `mediconnect-staging`, and `mediconnect-prod` under **Settings → Environments**. Add required reviewers to protect deployments if desired.
2. In each environment, add these secrets:
   - `AZURE_CLIENT_ID`
   - `AZURE_TENANT_ID`
   - `AZURE_SUBSCRIPTION_ID`
3. In each environment, add these variables for the existing Terraform state storage:
   - `TF_STATE_RG`
   - `TF_STATE_SA`
   - `TF_STATE_CONTAINER`
   - `TF_STATE_KEY` (use a distinct key for each environment)
   - `NAME_SUFFIX` (optional)
   - `MONITOR_ALERT_EMAIL` (optional)
4. In Microsoft Entra ID, add a federated credential to the Azure app for each GitHub environment. Use issuer `https://token.actions.githubusercontent.com`, audience `api://AzureADTokenExchange`, and subject `repo:Clevinrobert/MediConnect:environment:mediconnect-dev` (repeat with `staging` and `prod`).
5. Grant that app the Azure permissions used by the deployment: manage the Terraform resources, read/write the Terraform state blob, push to ACR, and get AKS credentials. The Terraform identity also needs permission to create role assignments if the Terraform configuration manages them.

The state account and container must already exist, and blob versioning or soft delete should be enabled for recovery. The workflow does not create or migrate the Terraform state backend.

## Deployment behavior

The workflow first applies core infrastructure, builds and pushes the eight images to ACR, then applies the workload configuration and checks Kubernetes rollouts. Database bootstrap is enabled by default and can be disabled in the manual run form. A failed CI job prevents deployment.
