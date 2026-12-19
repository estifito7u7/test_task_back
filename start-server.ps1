param([switch]$Restart, [switch]$PromptEmailPassword, [switch]$RotateJwtSigningKey, [string]$EmailHostUser)
$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
$taskSavedEmailPassword = Join-Path $taskRoot '.smtp-password.local'
if (-not $PromptEmailPassword -and -not $env:EMAIL_HOST_PASSWORD -and (Test-Path -LiteralPath $taskSavedEmailPassword)) {
    $taskSecurePassword = ConvertTo-SecureString (Get-Content -LiteralPath $taskSavedEmailPassword -Raw)
    $taskSecretPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($taskSecurePassword)
    try {
        $env:EMAIL_HOST_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($taskSecretPointer)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($taskSecretPointer)
    }
}
$taskJwtKeyFile = Join-Path $taskRoot '.jwt-signing-key.local'
if ($RotateJwtSigningKey -or (-not $env:JWT_SIGNING_KEY -and -not (Test-Path -LiteralPath $taskJwtKeyFile))) {
    $taskJwtBytes = New-Object byte[] 64
    $taskJwtGenerator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $taskJwtGenerator.GetBytes($taskJwtBytes)
    } finally {
        $taskJwtGenerator.Dispose()
    }
    $taskJwtPlainKey = [Convert]::ToBase64String($taskJwtBytes)
    [Array]::Clear($taskJwtBytes, 0, $taskJwtBytes.Length)
    $taskJwtSecureKey = ConvertTo-SecureString $taskJwtPlainKey -AsPlainText -Force
    ConvertFrom-SecureString $taskJwtSecureKey | Set-Content -LiteralPath $taskJwtKeyFile -NoNewline
    $env:JWT_SIGNING_KEY = $taskJwtPlainKey
    $taskJwtPlainKey = $null
} elseif (-not $env:JWT_SIGNING_KEY) {
    $taskJwtSecureKey = ConvertTo-SecureString (Get-Content -LiteralPath $taskJwtKeyFile -Raw)
    $taskJwtSecretPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($taskJwtSecureKey)
    try {
        $env:JWT_SIGNING_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($taskJwtSecretPointer)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($taskJwtSecretPointer)
    }
}
foreach ($taskProxy in @('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY')) {
    Remove-Item -LiteralPath "Env:$taskProxy" -ErrorAction SilentlyContinue
}
$env:PYTHONIOENCODING = 'utf-8'
& (Join-Path $taskRoot 'start-redis.ps1')
$taskListener = Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue
if ($taskListener) {
    $taskProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($taskListener[0].OwningProcess)"
    if (-not $Restart) { Write-Host 'El puerto 8000 ya esta activo. Usa -Restart para cargar cambios.'; exit 0 }
    $taskPythonPath = [IO.Path]::GetFullPath((Join-Path $taskRoot '.venv\Scripts\python.exe'))
    $taskExpectedCommand = '^"?' + [regex]::Escape($taskPythonPath) + '"?\s+-m\s+daphne\s+.*core\.asgi:application\s*$'
    $taskMatches = $taskProcess.CommandLine -match $taskExpectedCommand
    if (-not $taskMatches) { throw 'El puerto 8000 pertenece a otro proceso; no se detuvo.' }
    Stop-Process -Id $taskProcess.ProcessId
    for ($taskAttempt = 0; $taskAttempt -lt 20; $taskAttempt++) {
        if (-not (Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 250
    }
}
New-Item -ItemType Directory -Path (Join-Path $taskRoot '.tmp') -Force | Out-Null
if ($EmailHostUser) {
    $env:EMAIL_HOST_USER = $EmailHostUser
    $env:DEFAULT_FROM_EMAIL = $EmailHostUser
}
if ($PromptEmailPassword) {
    $taskSecurePassword = Read-Host 'Contraseña de aplicación SMTP' -AsSecureString
    if ($taskSecurePassword.Length -eq 0) { throw 'La contraseña de aplicación SMTP no puede estar vacía.' }
    ConvertFrom-SecureString $taskSecurePassword | Set-Content -LiteralPath $taskSavedEmailPassword -NoNewline
    $taskSecretPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($taskSecurePassword)
    try {
        $env:EMAIL_HOST_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($taskSecretPointer)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($taskSecretPointer)
    }
}
$taskServer = Start-Process -FilePath (Join-Path $taskRoot '.venv\Scripts\python.exe') -ArgumentList '-m daphne -b 127.0.0.1 -p 8000 core.asgi:application' -WorkingDirectory $taskRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $taskRoot '.tmp\asgi.stdout.log') -RedirectStandardError (Join-Path $taskRoot '.tmp\asgi.stderr.log')
for ($taskAttempt = 0; $taskAttempt -lt 40; $taskAttempt++) {
    Start-Sleep -Milliseconds 250
    if ($taskServer.HasExited) { throw 'Daphne termino. Revisa .tmp\asgi.stderr.log.' }
    if (Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue) { Write-Host 'Backend HTTP y WebSocket activo en 127.0.0.1:8000.'; exit 0 }
}
throw 'El backend no abrio el puerto 8000; revisa los registros.'
