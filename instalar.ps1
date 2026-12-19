# Instala ou atualiza o De-Para de Pedidos com a ultima versao publicada no GitHub.
#
#   irm https://raw.githubusercontent.com/Dioguim33/depara-pedidos/main/instalar.ps1 | iex
#
# - instala em %LOCALAPPDATA%\Programs\DeParaPedidos (nao precisa de administrador)
#   ($env:DEPARA_DESTINO troca a pasta; o botao "Atualizar" do programa usa a pasta onde ele esta)
# - nunca apaga clientes.txt nem config.json de uma instalacao anterior
# - fatores, clientes e modelos de PDF ficam em %LOCALAPPDATA%\DeParaPedidos (nao sao tocados)
# - cria os atalhos na Area de Trabalho e no Menu Iniciar ($env:DEPARA_SEM_ATALHOS = '1' pula)
# - abre o programa no fim ($env:DEPARA_NAO_ABRIR = '1' pula)
# Texto so com ASCII de proposito: o PowerShell 5.1 le script baixado sem BOM como ANSI.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # a barra de progresso deixa o download muito lento no PS 5.1
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$repo = 'Dioguim33/depara-pedidos'
$nome = 'DeParaPedidos'
$destino = if ($env:DEPARA_DESTINO) { $env:DEPARA_DESTINO } else { Join-Path $env:LOCALAPPDATA "Programs\$nome" }
$destino = [IO.Path]::GetFullPath($destino)

function Passo($texto) { Write-Host "  > $texto" -ForegroundColor Gray }

try {
    Write-Host ''
    Write-Host '  De-Para de Pedidos - instalando a versao mais nova' -ForegroundColor Cyan
    Write-Host ''

    Passo 'Fechando o programa (se estiver aberto)...'
    Get-Process $nome -ErrorAction SilentlyContinue | ForEach-Object { [void]$_.CloseMainWindow() }
    for ($i = 0; $i -lt 10 -and (Get-Process $nome -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 500 }
    Get-Process $nome -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 500

    Passo 'Baixando do GitHub...'
    $tmp = Join-Path $env:TEMP "$nome-instalacao"
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    New-Item -ItemType Directory $tmp | Out-Null
    $zip = Join-Path $tmp "$nome.zip"
    if ($env:DEPARA_ZIP) { Copy-Item $env:DEPARA_ZIP $zip }       # teste com um zip local
    else { Invoke-WebRequest "https://github.com/$repo/releases/latest/download/$nome.zip" -OutFile $zip -UseBasicParsing }
    Expand-Archive $zip -DestinationPath (Join-Path $tmp 'novo') -Force
    $novo = Join-Path $tmp "novo\$nome"
    if (-not (Test-Path (Join-Path $novo "$nome.exe"))) { throw "O arquivo baixado nao tem o $nome.exe." }

    Passo "Instalando em $destino ..."
    $antigo = "$destino.antigo"
    if (Test-Path $antigo) { Remove-Item $antigo -Recurse -Force }
    if (Test-Path $destino) {
        foreach ($proprio in 'clientes.txt', 'config.json') {     # o que e dele fica como esta
            $dele = Join-Path $destino $proprio
            if (Test-Path $dele) { Copy-Item $dele (Join-Path $novo $proprio) -Force }
        }
        Rename-Item $destino $antigo                             # troca inteira: nao sobra biblioteca velha
    }
    New-Item -ItemType Directory (Split-Path $destino) -Force | Out-Null
    Move-Item $novo $destino
    if (Test-Path $antigo) { Remove-Item $antigo -Recurse -Force -ErrorAction SilentlyContinue }
    Get-ChildItem $destino -Recurse -File | Unblock-File
    $exe = Join-Path $destino "$nome.exe"

    if ($env:DEPARA_SEM_ATALHOS -ne '1') {
        Passo 'Criando os atalhos...'
        $shell = New-Object -ComObject WScript.Shell
        $pedidos = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'De-Para Pedidos'
        New-Item -ItemType Directory $pedidos -Force | Out-Null
        $atalhos = @(
            @{ Arquivo = Join-Path ([Environment]::GetFolderPath('Desktop')) 'De-Para Pedidos.lnk'; Alvo = $exe },
            @{ Arquivo = Join-Path ([Environment]::GetFolderPath('Programs')) 'De-Para Pedidos.lnk'; Alvo = $exe },
            @{ Arquivo = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Pedidos (pasta).lnk'; Alvo = $pedidos }
        )
        foreach ($a in $atalhos) {
            $lnk = $shell.CreateShortcut($a.Arquivo)
            $lnk.TargetPath = $a.Alvo
            if ($a.Alvo -eq $exe) { $lnk.WorkingDirectory = $destino; $lnk.IconLocation = "$exe,0" }
            $lnk.Save()
        }
    }

    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host ''
    Write-Host '  Pronto! O programa esta abrindo.' -ForegroundColor Green
    if ($env:DEPARA_NAO_ABRIR -ne '1') { Start-Process $exe -WorkingDirectory $destino }
    Start-Sleep -Seconds 3
}
catch {
    Write-Host ''
    Write-Host "  Nao deu certo: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '  Confira a internet e tente de novo. Se continuar, mande um print desta tela.' -ForegroundColor Yellow
    if ((Test-Path "$destino.antigo") -and -not (Test-Path $destino)) { Rename-Item "$destino.antigo" $destino }
    Read-Host '  Aperte Enter para fechar'
}
