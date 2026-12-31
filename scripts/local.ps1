$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$runtime = (New-Item -ItemType Directory -Force .runtime).FullName
function Get-LocalSecret([string]$name) {
    $path = Join-Path $runtime $name
    if (!(Test-Path -LiteralPath $path)) {
        [IO.File]::WriteAllText($path, [guid]::NewGuid().ToString('N'))
    }
    return [IO.File]::ReadAllText($path).Trim()
}
$env:DB_URL = 'jdbc:mysql://127.0.0.1:23306/shijie?serverTimezone=Asia/Shanghai&useSSL=false&allowPublicKeyRetrieval=true'
$env:DB_USERNAME = 'shijie'
$env:DB_PASSWORD = Get-LocalSecret 'db.pass'
$env:REDIS_HOST = '127.0.0.1'
$env:REDIS_PORT = '26379'
$env:REDIS_PASSWORD = Get-LocalSecret 'redis.pass'
$env:WORKSPACE_AGENT_TOKEN = Get-LocalSecret 'agent.pass'
$env:WORKSPACE_AGENT_PORT = '8765'
$env:MATERIAL_PYTHON = Join-Path $PWD 'packages\materials\.venv\Scripts\python.exe'
$env:OTEL_TRACES_SAMPLER_PROBABILITY = '0'
$env:PYTHONUTF8 = '1'
$env:API_ORIGIN = 'http://127.0.0.1:8080'
