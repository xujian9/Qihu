$ErrorActionPreference = 'Stop'
$runtime = Join-Path $env:LOCALAPPDATA 'Qihu/LocalTest'
$server = Join-Path $runtime 'vision/b12774/llama-server.exe'
$model = Join-Path $runtime 'p101/Qwen3-0.6B-Q8_0.gguf'
$expected = '9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031'
if (!(Test-Path -LiteralPath $server -PathType Leaf) -or !(Test-Path -LiteralPath $model -PathType Leaf)) {
    throw 'The isolated llama.cpp binary or pinned Qwen GGUF is missing.'
}
if ((Get-FileHash -LiteralPath $model).Hash -ne $expected) {
    throw 'Pinned Qwen GGUF SHA-256 mismatch.'
}
if (Get-NetTCPConnection -State Listen -LocalPort 8074 -ErrorAction SilentlyContinue) {
    throw 'Port 8074 already has a listener. The existing process was left running.'
}
$freeKiB = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory
if ($freeKiB -lt 3MB) { throw 'The isolated text runtime requires 3 GiB free physical memory at startup.' }
$serverArgs = @('--alias','qihu-qwen3-06b-q8','--host','127.0.0.1','--port','8074',
    '-m',('"' + $model + '"'),'-ngl','0','-t','4','-c','4096','-np','1',
    '--no-webui','--no-cache-prompt','--log-disable')
$process = Start-Process -FilePath $server -ArgumentList $serverArgs -WindowStyle Hidden -PassThru
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    if ($process.HasExited) { throw 'The isolated text runtime exited during startup.' }
    try {
        $models = Invoke-RestMethod -Uri 'http://127.0.0.1:8074/v1/models' -TimeoutSec 2
        if (@($models.data.id) -contains 'qihu-qwen3-06b-q8') {
            Write-Output "Isolated Qwen text ready on loopback. PID $($process.Id)"
            return
        }
    } catch { Start-Sleep -Milliseconds 500 }
}
Stop-Process -InputObject $process -ErrorAction SilentlyContinue
throw 'The isolated text runtime did not become ready.'
