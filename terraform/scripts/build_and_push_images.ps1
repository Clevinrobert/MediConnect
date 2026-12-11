<#
.SYNOPSIS
    Builds and pushes all 8 MediConnect container images to the Terraform-provisioned ACR.
.EXAMPLE
    .\terraform\scripts\build_and_push_images.ps1
    .\terraform\scripts\build_and_push_images.ps1 -UseCloudBuild
#>
[CmdletBinding()]
param(
    [string]$TerraformDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string]$ImageTag = "",
    [switch]$UseCloudBuild
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $TerraformDir "..")).Path

Push-Location $TerraformDir
try {
    $AcrName = (terraform output -raw acr_name).Trim()
    $AcrLoginServer = (terraform output -raw acr_login_server).Trim()
    if (-not $ImageTag) {
        $ImageTag = (terraform output -raw image_tag).Trim()
    }
}
finally {
    Pop-Location
}

if (-not $AcrName -or -not $AcrLoginServer) {
    throw "Could not read acr_name / acr_login_server from Terraform outputs. Run Phase 1 'terraform apply' first."
}

$Services = @(
    @{ Name = "identity-service";         Context = "services/identity-service";         Dockerfile = "services/identity-service/Dockerfile" },
    @{ Name = "patient-provider-service"; Context = "services/patient-provider-service"; Dockerfile = "services/patient-provider-service/Dockerfile" },
    @{ Name = "appointment-service";      Context = "services/appointment-service";      Dockerfile = "services/appointment-service/Dockerfile" },
    @{ Name = "clinical-service";         Context = "services/clinical-service";         Dockerfile = "services/clinical-service/Dockerfile" },
    @{ Name = "notification-service";     Context = "services/notification-service";     Dockerfile = "services/notification-service/Dockerfile" },
    @{ Name = "telehealth-service";       Context = "services/telehealth-service";       Dockerfile = "services/telehealth-service/Dockerfile" },
    @{ Name = "billing-service";          Context = "services/billing-service";          Dockerfile = "services/billing-service/Dockerfile" },
    @{ Name = "frontend-portal";          Context = "MediConnect-main";                  Dockerfile = "MediConnect-main/Dockerfile.frontend" }
)

if (-not $UseCloudBuild) {
    Write-Host "Logging into ACR '$AcrName' ($AcrLoginServer)..." -ForegroundColor Cyan
    az acr login --name $AcrName
    if ($LASTEXITCODE -ne 0) { throw "az acr login failed." }
}

foreach ($svc in $Services) {
    $ImageRef = "$AcrLoginServer/$($svc.Name):$ImageTag"
    $ContextPath = Join-Path $RepoRoot $svc.Context
    $DockerfilePath = Join-Path $RepoRoot $svc.Dockerfile

    Write-Host "`n==> Building $($svc.Name) -> $ImageRef" -ForegroundColor Green
    if ($UseCloudBuild) {
        az acr build --registry $AcrName --image "$($svc.Name):$ImageTag" --file $DockerfilePath $ContextPath
        if ($LASTEXITCODE -ne 0) { throw "az acr build failed for $($svc.Name)." }
    }
    else {
        docker build --platform linux/amd64 -t $ImageRef -f $DockerfilePath $ContextPath
        if ($LASTEXITCODE -ne 0) { throw "docker build failed for $($svc.Name)." }

        docker push $ImageRef
        if ($LASTEXITCODE -ne 0) { throw "docker push failed for $($svc.Name)." }
    }
}

Write-Host "`nAll 8 MediConnect images pushed to $AcrLoginServer (tag: $ImageTag)." -ForegroundColor Cyan
