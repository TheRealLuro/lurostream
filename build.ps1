# Builds the hub and puts lurostream.exe next to this file.
# -Test also runs every test first.
param([switch]$Test)
$ErrorActionPreference = 'Stop'
$env:RUSTUP_HOME = 'E:\rust\rustup'
$env:CARGO_HOME = 'E:\rust\cargo'
$env:CARGO_TARGET_DIR = 'E:\rust\target\lurostream-hub'
$cargo = 'E:\rust\cargo\bin\cargo.exe'
$manifest = Join-Path $PSScriptRoot 'hub\Cargo.toml'
if ($Test) {
    & $cargo test --manifest-path $manifest
    if ($LASTEXITCODE -ne 0) { throw 'A test failed. The exe was not changed.' }
}
& $cargo build --release --manifest-path $manifest
if ($LASTEXITCODE -ne 0) { throw 'The build failed. The exe was not changed.' }
try {
    Copy-Item "$env:CARGO_TARGET_DIR\release\lurostream.exe" "$PSScriptRoot\lurostream.exe" -Force
} catch {
    throw 'lurostream.exe is in use. Close the hub and run this again.'
}
Write-Host "Ready: $PSScriptRoot\lurostream.exe"
