<#
.SYNOPSIS
    MediConnect Database SQL Query Utility
.DESCRIPTION
    Executes raw SQL queries directly against the active MediConnect database from PowerShell.
.EXAMPLE
    .\scripts\query_db.ps1 "SELECT id, username, email FROM users;"
.EXAMPLE
    .\scripts\query_db.ps1 "SELECT * FROM roles;"
.EXAMPLE
    .\scripts\query_db.ps1
    (Launches interactive SQL CLI)
#>

param(
    [Parameter(Position=0, Mandatory=$false, ValueFromRemainingArguments=$true)]
    [string[]]$Query
)

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$PythonExe = Join-Path $ProjectRoot "venv\Scripts\python.exe"
$QueryPy = Join-Path $ProjectRoot "scripts\query_db.py"

if (-not (Test-Path $PythonExe)) {
    Write-Error "Virtual environment not found at $PythonExe"
    exit 1
}

if ($Query) {
    $SqlString = $Query -join " "
    & $PythonExe "$QueryPy" "$SqlString"
} else {
    & $PythonExe "$QueryPy"
}
