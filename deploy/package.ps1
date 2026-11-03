<#
.SYNOPSIS
    打包后端部署包（tar.gz），用于上传到华为云 ECS。

.DESCRIPTION
    包含：backend/、deploy/、bridge/、README.md、LICENSE
    排除：运行时数据（data/runtime）、__pycache__、.git、node_modules、dist

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File deploy/package.ps1
#>

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist"
$out = Join-Path $dist "weavetime-backend.tar.gz"

New-Item -ItemType Directory -Force -Path $dist | Out-Null
if (Test-Path $out) { Remove-Item $out -Force }

Push-Location $root
try {
    tar -czf $out `
        --exclude "backend/data/runtime" `
        --exclude "__pycache__" `
        --exclude "*.pyc" `
        backend deploy bridge README.md LICENSE
    if ($LASTEXITCODE -ne 0) { throw "tar 打包失败（退出码 $LASTEXITCODE）" }
}
finally {
    Pop-Location
}

$size = [math]::Round((Get-Item $out).Length / 1KB, 1)
Write-Host "已生成：$out（$size KB）"
Write-Host ""
Write-Host "上传示例："
Write-Host "  scp `"$out`" ubuntu@<ECS公网IP>:/tmp/"
Write-Host ""
Write-Host "服务器解压："
Write-Host "  sudo mkdir -p /opt/weavetime && sudo tar -xzf /tmp/weavetime-backend.tar.gz -C /opt/weavetime"
Write-Host ""
Write-Host "随后按 deploy/README.md 第 2 节配置 systemd 与 /etc/weavetime/weavetime.env。"
