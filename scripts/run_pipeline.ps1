param(
  [switch]$DryRun = $false
)

$cmd = "python -m src.main --config configs/sources.json --env-file .env"
if ($DryRun) {
  $cmd = "$cmd --dry-run"
}

Write-Host "Running: $cmd"
Invoke-Expression $cmd
