$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\local.ps1"
$mentors = (Resolve-Path services/mentors/.venv/Scripts/python.exe).Path
$jar = (Resolve-Path services/api/target/*-SNAPSHOT.jar).Path
if (!(Test-Path $env:MATERIAL_PYTHON)) { throw 'Install parser dependencies first.' }
if (!$env:ECNU_CHAT_API_KEY -and !$env:STUDY_API_KEY) { Write-Warning 'Choose a generation model and enter an API key in the workspace before using mentors.' }
foreach ($port in 8080,8765,5173) {
    if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $port) {
        throw "Port $port is already in use."
    }
}
docker compose -f infra/compose.yaml up -d --wait
if ($LASTEXITCODE) { throw 'Could not start MySQL or Redis.' }
$children = @()
try {
    function Start-LocalService($exe,$arguments,$name) {
        Start-Process -FilePath $exe -ArgumentList $arguments -WindowStyle Hidden -PassThru -WorkingDirectory $PWD.Path `
            -RedirectStandardOutput "$runtime/$name.log" -RedirectStandardError "$runtime/$name.err.log"
    }
    $children += Start-LocalService $mentors 'services/mentors/run.py' 'mentors'
    $children += Start-LocalService 'java.exe' "-jar `"$jar`" --server.address=127.0.0.1 --server.port=8080 --spring.profiles.active=demo --vector.db.enabled=false --visionary.demo-scenario.seed-on-startup=false" 'api'
    for ($i=0; $i -lt 120; $i++) {
        if ($children.HasExited -contains $true) { throw 'Service stopped. See .runtime logs.' }
        $ports = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port
        if ($ports -contains 8080 -and $ports -contains 8765) { break }
        Start-Sleep 1
    }
    if ($i -ge 120) { throw 'Startup timed out. See .runtime logs.' }
    npm.cmd --prefix apps/web run dev -- --host 127.0.0.1 --port 5173 --strictPort
} finally {
    foreach ($child in $children) {
        if (!$child.HasExited) { Stop-Process -InputObject $child }
    }
}
