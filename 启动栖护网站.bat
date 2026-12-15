@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "QIHU_URL=http://127.0.0.1:4324"
set "QIHU_MODE="
if /i "%~1"=="--cloud-text" set "QIHU_MODE=-CloudText"
powershell -NoProfile -Command "try { $r=Invoke-RestMethod -TimeoutSec 3 -Uri '%QIHU_URL%/api/v1/health/ready'; if($r.database -eq 'mysql' -and $r.redis -eq 'ok'){exit 0};exit 1 }catch{exit 1}"
if errorlevel 1 (
    pwsh -NoProfile -File "%~dp0scripts\local-test\launcher.ps1" -Action start %QIHU_MODE%
    if errorlevel 1 exit /b 1
)
start "" "%QIHU_URL%/elder/companion"
