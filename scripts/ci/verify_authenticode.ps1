# ACAS Authenticode check for GitHub Actions (same file in every ACAS desktop repo).
# Runs `signtool verify /pa /v` on every file given (a comma- or newline-separated list, as passed to
# the Artifact Signing action) and fails if any file is unsigned, untrusted or untimestamped.
#
#   pwsh scripts/ci/verify_authenticode.ps1 -Files "C:\a\app.exe,C:\a\setup.exe"
param(
    [Parameter(Mandatory = $true)][string]$Files
)
$ErrorActionPreference = "Stop"

$kits = Join-Path ${env:ProgramFiles(x86)} "Windows Kits\10\bin"
$signtool = Get-ChildItem $kits -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match '\\x64\\' } | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $signtool) { throw "signtool.exe was not found under $kits" }
"signtool: $($signtool.FullName)"

$list = $Files -split "[,`r`n]+" | ForEach-Object { $_.Trim() } | Where-Object { $_ }
if (-not $list) { throw "No files to verify" }
$failed = @()
foreach ($file in $list) {
    if (-not (Test-Path $file)) { $failed += "$file (missing)"; continue }
    "== $file"
    & $signtool.FullName verify /pa /v $file | Select-String -Pattern "Issued to:|Signing Certificate Chain|The signature is timestamped|Successfully verified|SignTool Error|Number of" | ForEach-Object { "   $_" }
    if ($LASTEXITCODE -ne 0) { $failed += $file; continue }
    $sig = Get-AuthenticodeSignature $file
    if (-not $sig.TimeStamperCertificate) { $failed += "$file (no timestamp)" }
    "   Status: $($sig.Status); signer: $($sig.SignerCertificate.Subject)"
}
if ($failed) { throw ("Authenticode verification failed for: " + ($failed -join "; ")) }
"All $($list.Count) file(s) carry a valid, timestamped Authenticode signature."
