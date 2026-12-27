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
$exe = "$PSScriptRoot\lurostream.exe"
$old = "$PSScriptRoot\lurostream.old.exe"
Remove-Item $old -Force -ErrorAction SilentlyContinue
try {
    Copy-Item "$env:CARGO_TARGET_DIR\release\lurostream.exe" $exe -Force
} catch {
    # The hub is open. Windows lets a running program be renamed, so it can stay open until the owner closes it.
    Move-Item $exe $old -Force
    Copy-Item "$env:CARGO_TARGET_DIR\release\lurostream.exe" $exe
    Write-Host 'The hub is open. Close it and open lurostream.exe again to get the new version.'
}
Write-Host "Ready: $exe"
