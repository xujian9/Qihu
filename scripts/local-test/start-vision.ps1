param([switch]$PassThru)
$ErrorActionPreference = 'Stop'
$visionRoot = Join-Path $env:LOCALAPPDATA 'Qihu/LocalTest/vision'
$server = Join-Path $visionRoot 'b12774/llama-server.exe'
$model = Join-Path $visionRoot 'SmolVLM-256M-Instruct-Q8_0.gguf'
$projector = Join-Path $visionRoot 'mmproj-SmolVLM-256M-Instruct-Q8_0.gguf'
foreach ($entry in @($server, $model, $projector)) {
    if (!(Test-Path -LiteralPath $entry -PathType Leaf)) { throw "Missing isolated vision component: $entry" }
}
if (Get-NetTCPConnection -State Listen -LocalPort 8073 -ErrorAction SilentlyContinue) {
    throw 'Port 8073 is already in use. Leave the existing process running.'
}
$visionArgs = @('--alias', 'qihu-smolvlm', '--host', '127.0.0.1', '--port', '8073',
    '-m', ('"' + $model + '"'), '--mmproj', ('"' + $projector + '"'), '-ngl', '0',
    '-t', '3', '-c', '2048', '-np', '1', '--no-webui', '--no-cache-prompt', '--no-warmup', '--log-disable')
$process = Start-Process -FilePath $server -ArgumentList $visionArgs -WindowStyle Hidden -PassThru
for ($attempt = 0; $attempt -lt 20; $attempt++) {
    if ($process.HasExited) { throw 'The isolated vision runtime exited before becoming ready.' }
    try {
        if ((Invoke-RestMethod -Uri 'http://127.0.0.1:8073/health' -TimeoutSec 1).status -eq 'ok') {
            if ($PassThru) { return $process }
            Write-Output "Isolated vision ready on loopback. PID $($process.Id)"
            return
        }
    } catch { Start-Sleep -Milliseconds 250 }
}
Stop-Process -InputObject $process -ErrorAction SilentlyContinue
throw 'The isolated vision runtime did not become ready.'
