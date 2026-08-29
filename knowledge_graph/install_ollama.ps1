# 需要管理员权限
if (-NOT ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole] "Administrator")) {
    Write-Warning "请以管理员身份运行此脚本"
    exit
}

Write-Host "=== 第1步：设置环境变量 ===" -ForegroundColor Green
[System.Environment]::SetEnvironmentVariable('OLLAMA_MODELS', 'D:\Program Files\Ollama', 'User')
$env:OLLAMA_MODELS = 'D:\Program Files\Ollama'
Write-Host "环境变量已设置：$env:OLLAMA_MODELS" -ForegroundColor Cyan

Write-Host "`n=== 第2步：创建目录 ===" -ForegroundColor Green
New-Item -ItemType Directory -Force -Path "D:\Program Files\Ollama" | Out-Null
Write-Host "目录已创建：D:\Program Files\Ollama" -ForegroundColor Cyan

Write-Host "`n=== 第3步：下载 Ollama ===" -ForegroundColor Green
$ProgressPreference = 'SilentlyContinue'
Invoke-WebRequest -Uri "https://ollama.com/download/OllamaSetup.exe" -OutFile "$env:TEMP\OllamaSetup.exe"
Write-Host "下载完成" -ForegroundColor Cyan

Write-Host "`n=== 第4步：安装 Ollama ===" -ForegroundColor Green
Start-Process -FilePath "$env:TEMP\OllamaSetup.exe" -ArgumentList "/S" -Wait
Remove-Item "$env:TEMP\OllamaSetup.exe"
Write-Host "安装完成" -ForegroundColor Cyan

Write-Host "`n=== 第5步：启动服务 ===" -ForegroundColor Green
Stop-Process -Name "ollama" -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3
Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden
Start-Sleep -Seconds 5
Write-Host "服务已启动" -ForegroundColor Cyan

Write-Host "`n=== 第6步：验证安装 ===" -ForegroundColor Green
& ollama --version

Write-Host "`n=== 安装完成！===" -ForegroundColor Green
Write-Host "模型将保存在：D:\Program Files\Ollama" -ForegroundColor Yellow
Write-Host "现在可以运行：ollama pull qwen2.5:7b-instruct-q4_0" -ForegroundColor Yellow
