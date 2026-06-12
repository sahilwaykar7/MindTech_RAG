# Run from project root: .\scripts\run-frontend.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location (Join-Path $root "frontend")
if (-not (Test-Path "node_modules")) { npm.cmd install }
npm.cmd run dev
