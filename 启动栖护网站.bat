@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "QIHU_URL=http://127.0.0.1:4324"
set "QIHU_MODE="
set "PS_CMD=powershell"
where pwsh >nul 2>nul && set "PS_CMD=pwsh"

if /i "%~1"=="--stop" (
    echo 正在停止栖护本地服务...
    %PS_CMD% -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\local-test\launcher.ps1" -Action stop
    echo 已停止。
    pause
    exit /b 0
)

if /i "%~1"=="--cloud-text" set "QIHU_MODE=-CloudText"

echo 正在检查栖护服务状态...
powershell -NoProfile -Command "try { $r=Invoke-RestMethod -TimeoutSec 3 -Uri '%QIHU_URL%/api/v1/health/ready'; if($r.database -eq 'mysql' -and $r.redis -eq 'ok'){exit 0}; exit 1 } catch { exit 1 }"
if errorlevel 1 (
    echo 正在启动栖护本地全栈服务（MySQL / Redis / RAG 537段 / Qwen3-4B / 视觉 / 前端）...
    %PS_CMD% -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\local-test\launcher.ps1" -Action start %QIHU_MODE%
    if errorlevel 1 (
        echo.
        echo [错误] 启动失败，请查看上方提示或 %%LOCALAPPDATA%%\Qihu\LocalTest 下的日志。
        pause
        exit /b 1
    )
)

echo 服务已就绪，正在打开栖护网站：%QIHU_URL%/elder/companion
start "" "%QIHU_URL%/elder/companion"
exit /b 0
