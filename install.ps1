$ErrorActionPreference = "Stop"

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "Installing uv..."
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

$works = $false
if (Get-Command cconnect -ErrorAction SilentlyContinue) {
  cconnect --version | Out-Null
  $works = $LASTEXITCODE -eq 0
}

if ($works) {
  cconnect update
} else {
  $install = "tool", "install", "--upgrade", "--python", ">=3.15.2", "cconnect"
  uv @install
  if ($LASTEXITCODE -ne 0) { uv tool run uv@latest @install }
  uv tool update-shell
}

if ($LASTEXITCODE -eq 0) {
  Write-Host ""
  Write-Host "CConnect installed. Serve it with:  cconnect"
  Write-Host "Everything it can do:               cconnect --help"
}
