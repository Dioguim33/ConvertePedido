# Lanca uma versao nova: testa, grava o numero em core\versao.py, faz o commit, cria a tag e envia.
# O GitHub (Actions) gera o .exe e publica; o programa instalado mostra "Atualizar para ..." sozinho.
#   .\lancar-versao.ps1            (sugere a proxima versao)
#   .\lancar-versao.ps1 1.2.0
param([string]$Versao)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$arquivo = 'core\versao.py'
$atual = [regex]::Match((Get-Content $arquivo -Raw), 'VERSAO = "([^"]+)"').Groups[1].Value
$partes = $atual.Split('.') | ForEach-Object { [int]$_ }
$sugestao = "$($partes[0]).$($partes[1]).$($partes[2] + 1)"
if (-not $Versao) {
    $Versao = Read-Host "Versao atual: $atual. Nova versao [Enter = $sugestao]"
    if (-not $Versao) { $Versao = $sugestao }
}
if ($Versao -notmatch '^\d+\.\d+\.\d+$') { throw "Use o formato 1.2.3 (veio '$Versao')." }
if ([version]$Versao -le [version]$atual) { throw "A versao nova ($Versao) precisa ser maior que a atual ($atual)." }

Write-Host "Rodando os testes..." -ForegroundColor Cyan
& .venv\Scripts\python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Testes falharam: nada foi enviado.' }

$texto = (Get-Content $arquivo -Raw -Encoding UTF8) -replace 'VERSAO = "[^"]+"', "VERSAO = `"$Versao`""
[IO.File]::WriteAllText((Resolve-Path $arquivo), $texto)   # UTF-8 sem BOM (Set-Content do PS 5.1 poria BOM)
git add -A
git commit -m "Versao $Versao"
git tag "v$Versao"
git push
git push origin "v$Versao"

Write-Host ''
Write-Host "Enviado! O GitHub esta gerando a versao $Versao (leva uns 5 minutos)." -ForegroundColor Green
Write-Host "Acompanhar: gh run watch   |   Pronto em: https://github.com/Dioguim33/depara-pedidos/releases"
