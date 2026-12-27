# Builds the hub and puts lurostream.exe next to this file. Needs Rust (rustup.rs) and the Visual Studio C++ build tools.
# -Test also runs every test first.
param([switch]$Test)
$ErrorActionPreference = 'Stop'
$hub = Join-Path $PSScriptRoot 'hub'
$out = if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { Join-Path $hub 'target' }
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) { throw 'Rust is missing. Install it from https://rustup.rs and open a new terminal.' }
if ($Test) {
    & cargo test --manifest-path "$hub\Cargo.toml"
    if ($LASTEXITCODE -ne 0) { throw 'A test failed. The exe was not changed.' }
}
& cargo build --release --manifest-path "$hub\Cargo.toml"
if ($LASTEXITCODE -ne 0) { throw 'The build failed. The exe was not changed.' }
$exe = "$PSScriptRoot\lurostream.exe"
$old = "$PSScriptRoot\lurostream.old.exe"
Remove-Item $old -Force -ErrorAction SilentlyContinue
try {
    Copy-Item "$out\release\lurostream.exe" $exe -Force
} catch {
    # The hub is open. Windows lets a running program be renamed, so it can stay open until you close it.
    Move-Item $exe $old -Force
    Copy-Item "$out\release\lurostream.exe" $exe
    Write-Host 'The hub is open. Close it and open lurostream.exe again to get the new version.'
}
Write-Host "Ready: $exe"
