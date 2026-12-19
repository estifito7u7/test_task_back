$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
$taskPython = Join-Path $taskRoot '.venv\Scripts\python.exe'
$taskRedisUrl = if ($env:REDIS_URL) { $env:REDIS_URL } else { 'redis://127.0.0.1:6379/0' }
function Test-TaskRedis {
    $taskProbe = @'
import redis,sys
try:
    redis.Redis.from_url(sys.argv[1],socket_connect_timeout=1,socket_timeout=1).ping()
except Exception:
    sys.exit(1)
'@
    & $taskPython -c $taskProbe $taskRedisUrl
    return $LASTEXITCODE -eq 0
}
if (Test-TaskRedis) { Write-Host 'Redis disponible.'; exit 0 }
if ($taskRedisUrl -ne 'redis://127.0.0.1:6379/0') { throw 'Redis remoto no responde. Revisa REDIS_URL.' }
$taskRedis = Get-ChildItem -LiteralPath (Join-Path $taskRoot '.tools\redis') -Filter redis-server.exe -Recurse | Select-Object -First 1
if (-not $taskRedis) { throw 'No se encontro redis-server.exe en .tools\redis.' }
$taskLogs = Join-Path $taskRoot '.tmp'
New-Item -ItemType Directory -Path $taskLogs -Force | Out-Null
Start-Process -FilePath $taskRedis.FullName -ArgumentList '--bind 127.0.0.1 --port 6379 --protected-mode yes' -WorkingDirectory $taskLogs -WindowStyle Hidden -RedirectStandardOutput (Join-Path $taskLogs 'redis.stdout.log') -RedirectStandardError (Join-Path $taskLogs 'redis.stderr.log')
for ($taskAttempt = 0; $taskAttempt -lt 20; $taskAttempt++) {
    Start-Sleep -Milliseconds 250
    if (Test-TaskRedis) { Write-Host 'Redis iniciado en 127.0.0.1:6379.'; exit 0 }
}
throw 'Redis no arranco; revisa .tmp\redis.stderr.log.'
