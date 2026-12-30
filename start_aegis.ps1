# Compatibility entry point for the validated Windows startup script.
& (Join-Path $PSScriptRoot "Start-AEGIS.ps1") @args
exit $LASTEXITCODE
