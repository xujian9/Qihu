param([Parameter(Mandatory)][string]$Config)
$ErrorActionPreference = 'Stop'
$spec = Get-Content -Raw -LiteralPath $Config | ConvertFrom-Json
if ($spec.model -ne 'Qwen/Qwen3-4B' -or $spec.revision -ne '1cfa9a7208912126459214e8b04321603b3df60c' -or
    $spec.kind -ne 'unmerged-base' -or $spec.quantization -ne 'Q4_K_M' -or $spec.sha256 -notmatch '^[a-f0-9]{64}$') {
    throw 'Expected a verified, unmerged Qwen3-4B configuration.'
}
if ((Get-FileHash -LiteralPath $spec.gguf).Hash -ne $spec.sha256) { throw 'Chat GGUF SHA-256 mismatch.' }
if ((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory -lt 6MB) { throw '4B chat needs 6 GiB available RAM before startup.' }
if (Get-NetTCPConnection -State Listen -LocalPort 8075 -ErrorAction SilentlyContinue) { throw 'Local chat port 8075 is occupied.' }
$native = if ($spec.device) { @('--device', $spec.device, '-ngl', '99') } else { @('-ngl','0') }
$keyBytes = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($keyBytes); $key = ([BitConverter]::ToString($keyBytes) -replace '-','')
$serverArgs = @('-m', ('"' + $spec.gguf + '"'), '--alias','qihu-qwen3-4b-base','--host','127.0.0.1','--port','8075',
    '-c','4096','-np','1','-t','4','--no-webui','--no-cache-prompt','--log-disable','--jinja','--reasoning','off') + $native
$venv = Join-Path $PSScriptRoot '../../backend/.venv/Scripts/python.exe'
$python = & $venv -c 'import sys; print(sys._base_executable)'
if ($LASTEXITCODE -ne 0) { throw 'Could not locate the Windows Python executable.' }
$supervisor = Join-Path $PSScriptRoot 'chat4b_supervisor.py'
$log = Join-Path $env:LOCALAPPDATA 'Qihu/LocalTest/chat-worker-supervisor.log'
$child = $null
$ready = $false
try {
    $env:QIHU_LOCAL_CHAT_KEY = $key
    $child = Start-Process -FilePath $python -ArgumentList (@(('"' + $supervisor + '"'),('"' + $spec.server + '"')) + $serverArgs) -WindowStyle Hidden -PassThru -RedirectStandardError $log
    $deadline = (Get-Date).AddSeconds(70)
    while ((Get-Date) -lt $deadline -and -not $child.HasExited) {
        try {
            $result = Invoke-RestMethod -Uri 'http://127.0.0.1:8075/v1/models' -TimeoutSec 2 -Headers @{ Authorization = "Bearer $key" }
            if (@($result.data.id) -contains 'qihu-qwen3-4b-base') {
                $ready = $true
                $env:QIHU_LOCAL_CHAT_KEY = $key
                return $child
            }
        } catch {}
        Start-Sleep -Milliseconds 300
    }
    throw '4B chat did not load successfully.'
} finally {
    if (-not $ready) { Remove-Item Env:QIHU_LOCAL_CHAT_KEY -ErrorAction SilentlyContinue }
    if (-not $ready -and $child -and -not $child.HasExited) { Stop-Process -InputObject $child }
}
