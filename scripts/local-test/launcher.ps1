param([ValidateSet('start','stop')][string]$Action = 'start', [switch]$LocalText, [switch]$CloudText,
    [string]$ShadowConfig, [string]$Local4BConfig, [switch]$AllowCloudChoice)
$ErrorActionPreference = 'Stop'
if ($LocalText -and $CloudText) { throw 'Choose either LocalText or CloudText.' }
if ($CloudText -and -not $env:DASHSCOPE_API_KEY) { throw 'Set DASHSCOPE_API_KEY before enabling cloud text.' }
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$runtime = Join-Path $env:LOCALAPPDATA 'Qihu/LocalTest'
$settings = Join-Path $runtime 'settings.env'
$state = Join-Path $runtime 'web-processes.json'
if (-not $LocalText -and -not $CloudText -and -not $Local4BConfig) {
    $candidate = Join-Path $runtime 'chat-4b.json'
    if (Test-Path -LiteralPath $candidate) { $Local4BConfig = $candidate }
}
if ($Local4BConfig -and ($CloudText -or $LocalText)) { throw 'Choose one default text model.' }
if ($AllowCloudChoice -and (-not $Local4BConfig -or -not $env:DASHSCOPE_API_KEY)) {
    throw 'Optional cloud requires the local 4B configuration and DASHSCOPE_API_KEY.'
}

function Get-WslPath($path) {
    $result = & wsl.exe -d Ubuntu -u root -- wslpath -a $path.Replace('\','/')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve the isolated WSL path.' }
    ($result | Select-Object -Last 1).Trim()
}
function Invoke-TestCompose {
    $config = Get-WslPath (Join-Path $PSScriptRoot 'compose.yaml')
    $envFile = Get-WslPath $settings
    & wsl.exe -d Ubuntu -u root -- docker compose -p qihu-local-test --env-file $envFile -f $config @args
    if ($LASTEXITCODE -ne 0) { throw 'Isolated Compose command failed.' }
}
if ($Action -eq 'stop') {
    if (Test-Path -LiteralPath $state) {
        foreach ($entry in (Get-Content -Raw -LiteralPath $state | ConvertFrom-Json)) {
            $proc = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
            if ($proc -and $proc.StartTime.ToUniversalTime().Ticks -eq $entry.created) {
                Stop-Process -InputObject $proc
            }
        }
    }
    if (Test-Path -LiteralPath $settings) { Invoke-TestCompose stop }
    exit
}

$python = Join-Path $root 'backend/.venv/Scripts/python.exe'
$node = (Get-Command node.exe).Source
$frontend = Join-Path $root 'frontend'
if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath "$frontend/node_modules/vite/bin/vite.js")) {
    throw 'Install the existing project dependencies before launching the isolated test.'
}
$listeners = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
    Where-Object { $_.LocalPort -in 4324,8024,13324,16324 }
if ($listeners) {
    $listeners | Select-Object LocalAddress,LocalPort,OwningProcess | Format-Table
    throw 'A test port is already in use. Existing listeners were left running.'
}
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
if (!(Test-Path -LiteralPath $settings)) {
    $values = foreach ($key in 'MYSQL_PASSWORD','MYSQL_ROOT_PASSWORD','JWT_SECRET') {
        $randBytes = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($randBytes)
        'QIHU_TEST_' + $key + '=' + ([BitConverter]::ToString($randBytes) -replace '-','')
    }
    $values | Set-Content -Encoding ascii -LiteralPath $settings
}
$rag = Join-Path $runtime 'rag'
if (!(Test-Path -LiteralPath $rag)) {
    $stage = Join-Path $runtime ('rag-staging-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $stage | Out-Null
    Copy-Item -LiteralPath (Join-Path $root 'data/rag/indexes'),(Join-Path $root 'data/rag/processed') -Destination $stage -Recurse
    Move-Item -LiteralPath $stage -Destination $rag
}
Invoke-TestCompose up -d --wait --wait-timeout 120

$serve = Join-Path $PSScriptRoot 'serve.py'
$processes = @()
try {
    $keepAlive = @{
        FilePath=(Get-Command wsl.exe).Source
        ArgumentList=@('-d','Ubuntu','-u','root','--','sleep','infinity')
        WindowStyle='Hidden'
        PassThru=$true
    }
    $processes += Start-Process @keepAlive
    & $python $serve migrate --runtime $runtime
    if ($LASTEXITCODE -ne 0) { throw 'Isolated migration failed.' }
    $apiArgs = @{
        FilePath=$python
        ArgumentList=@(('"' + $serve + '"'),'api','--runtime',('"' + $runtime + '"'))
        WorkingDirectory=(Join-Path $root 'backend')
        WindowStyle='Hidden'
        PassThru=$true
        RedirectStandardOutput=(Join-Path $runtime 'api.stdout.log')
        RedirectStandardError=(Join-Path $runtime 'api.stderr.log')
    }
    if ($LocalText) { $apiArgs.ArgumentList += '--local-text' }
    if ($CloudText) { $apiArgs.ArgumentList += '--cloud-text' }
    if ($Local4BConfig) {
        $processes += & (Join-Path $PSScriptRoot 'start-chat4b.ps1') -Config $Local4BConfig
        $apiArgs.ArgumentList += '--local-first'
        if ($AllowCloudChoice) { $apiArgs.ArgumentList += '--allow-cloud-choice' }
    }
    $visionWeights = Join-Path $runtime 'vision/SmolVLM-256M-Instruct-Q8_0.gguf'
    if ((Test-Path -LiteralPath $visionWeights -PathType Leaf) -and
        -not (Get-NetTCPConnection -State Listen -LocalPort 8073 -ErrorAction SilentlyContinue)) {
        try {
            $processes += & (Join-Path $PSScriptRoot 'start-vision.ps1') -PassThru
        } catch {
            Write-Warning "Isolated vision unavailable: $($_.Exception.Message)"
        }
    }
    if (-not $ShadowConfig -and (Test-Path -LiteralPath (Join-Path $runtime 'shadow-4b.json'))) {
        $ShadowConfig = Join-Path $runtime 'shadow-4b.json'
    }
    if ($ShadowConfig) { $apiArgs.ArgumentList += @('--shadow-config', ('"' + (Resolve-Path -LiteralPath $ShadowConfig).Path + '"')) }
    $processes += Start-Process @apiArgs
    $env:VITE_API_PROXY_TARGET = 'http://127.0.0.1:8024'
    $env:VITE_API_BASE_URL = '/api/v1'
    $env:VITE_API_MODE = 'api'
    $env:VITE_LOCAL_TEST = '1'
    $webArgs = @{
        FilePath=$node
        ArgumentList=@('node_modules/vite/bin/vite.js','--mode','p1','--host','127.0.0.1','--port','4324','--strictPort')
        WorkingDirectory=$frontend
        WindowStyle='Hidden'
        PassThru=$true
        RedirectStandardOutput=(Join-Path $runtime 'web.stdout.log')
        RedirectStandardError=(Join-Path $runtime 'web.stderr.log')
    }
    $processes += Start-Process @webArgs
    $processes | ForEach-Object { @{ id=$_.Id; created=$_.StartTime.ToUniversalTime().Ticks } } |
        ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath $state
    $readyUntil = [DateTime]::UtcNow.AddSeconds(90)
    while ([DateTime]::UtcNow -lt $readyUntil) {
        if ($processes | Where-Object HasExited) { throw 'A test web process exited. Check the local logs.' }
        try {
            $health = Invoke-RestMethod -TimeoutSec 3 -Uri 'http://127.0.0.1:4324/api/v1/health/ready'
            if ($health.database -eq 'mysql' -and $health.redis -eq 'ok') {
                Write-Output 'Isolated MySQL, Redis, FastAPI and Vue ready at http://127.0.0.1:4324'
                return
            }
        } catch {}
        Start-Sleep -Milliseconds 500
    }
    throw 'The isolated HTTP readiness check timed out.'
} catch {
    $processes | Where-Object { !$_.HasExited } | Stop-Process
    throw
}
