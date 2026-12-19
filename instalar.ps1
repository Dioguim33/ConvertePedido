# Instala ou atualiza o ConvertePedido com uma versao publicada no GitHub (Releases).
#
# Primeira instalacao: "Instalar ConvertePedido.cmd" (dois cliques), que roda este script da ultima versao.
# Atualizacao: o botao "Atualizar" do programa roda o instalar.ps1 anexado na versao nova.
#
# - instala em %LOCALAPPDATA%\Programs\ConvertePedido (nao precisa de administrador)
#   $env:CONVERTE_DESTINO troca a pasta; $env:CONVERTE_VERSAO = '1.2.0' instala essa versao (senao, a ultima)
# - nunca apaga clientes.txt nem config.json de uma instalacao anterior
# - fatores, clientes e modelos de PDF ficam em %LOCALAPPDATA%\ConvertePedido (nao sao tocados)
# - quem tinha o programa com o nome antigo (DeParaPedidos) e migrado: arquivos, pasta e atalhos
# - cria os atalhos na Area de Trabalho e no Menu Iniciar ($env:CONVERTE_SEM_ATALHOS = '1' pula)
# - abre o programa no fim ($env:CONVERTE_NAO_ABRIR = '1' pula); $env:CONVERTE_ZIP = zip local (teste)
# Texto so com ASCII de proposito: o PowerShell 5.1 le script baixado sem BOM como ANSI.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # a barra de progresso deixa o download muito lento no PS 5.1
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$repo = 'Dioguim33/ConvertePedido'
$nome = 'ConvertePedido'
$programas = Join-Path $env:LOCALAPPDATA 'Programs'
$destino = if ($env:CONVERTE_DESTINO) { $env:CONVERTE_DESTINO } else { Join-Path $programas $nome }
$destino = [IO.Path]::GetFullPath($destino)
$antigoNome = Join-Path $programas 'DeParaPedidos'   # instalacao com o nome antigo (ate a versao 1.1)
$desktop = [Environment]::GetFolderPath('Desktop')
$menu = [Environment]::GetFolderPath('Programs')

function Passo($texto) { Write-Host "  > $texto" -ForegroundColor Gray }

try {
    Write-Host ''
    Write-Host '  ConvertePedido - instalando a versao mais nova' -ForegroundColor Cyan
    Write-Host ''

    Passo 'Fechando o programa (se estiver aberto)...'
    $abertos = { Get-Process $nome, 'DeParaPedidos' -ErrorAction SilentlyContinue }
    & $abertos | ForEach-Object { [void]$_.CloseMainWindow() }
    for ($i = 0; $i -lt 10 -and (& $abertos); $i++) { Start-Sleep -Milliseconds 500 }
    & $abertos | Stop-Process -Force
    Start-Sleep -Milliseconds 500

    Passo 'Baixando do GitHub...'
    $tmp = Join-Path $env:TEMP "$nome-instalacao"
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    New-Item -ItemType Directory $tmp | Out-Null
    $zip = Join-Path $tmp "$nome.zip"
    $url = if ($env:CONVERTE_VERSAO) { "https://github.com/$repo/releases/download/v$($env:CONVERTE_VERSAO)/$nome.zip" }
           else { "https://github.com/$repo/releases/latest/download/$nome.zip" }
    if ($env:CONVERTE_ZIP) { Copy-Item $env:CONVERTE_ZIP $zip } else { Invoke-WebRequest $url -OutFile $zip -UseBasicParsing }
    Expand-Archive $zip -DestinationPath (Join-Path $tmp 'novo') -Force
    $novo = Join-Path $tmp "novo\$nome"
    if (-not (Test-Path (Join-Path $novo "$nome.exe"))) { throw "O arquivo baixado nao tem o $nome.exe." }

    Passo "Instalando em $destino ..."
    foreach ($proprio in 'clientes.txt', 'config.json') {          # o que e dele fica como esta
        foreach ($origem in $destino, $antigoNome) {
            $dele = Join-Path $origem $proprio
            if (Test-Path $dele) { Copy-Item $dele (Join-Path $novo $proprio) -Force; break }
        }
    }
    $reserva = "$destino.antigo"
    if (Test-Path $reserva) { Remove-Item $reserva -Recurse -Force }
    if (Test-Path $destino) { Rename-Item $destino $reserva }      # troca inteira: nao sobra biblioteca velha
    New-Item -ItemType Directory (Split-Path $destino) -Force | Out-Null
    Move-Item $novo $destino
    if (Test-Path $reserva) { Remove-Item $reserva -Recurse -Force -ErrorAction SilentlyContinue }
    Get-ChildItem $destino -Recurse -File | Unblock-File
    $exe = Join-Path $destino "$nome.exe"

    if ((Test-Path $antigoNome) -and ($antigoNome -ne $destino)) {  # nome antigo: sai a pasta e os atalhos
        Remove-Item $antigoNome -Recurse -Force -ErrorAction SilentlyContinue
    }
    foreach ($velho in (Join-Path $desktop 'De-Para Pedidos.lnk'), (Join-Path $menu 'De-Para Pedidos.lnk')) {
        if (Test-Path $velho) { Remove-Item $velho -Force -ErrorAction SilentlyContinue }
    }

    if ($env:CONVERTE_SEM_ATALHOS -ne '1') {
        Passo 'Criando os atalhos...'
        $shell = New-Object -ComObject WScript.Shell
        $pedidos = Join-Path ([Environment]::GetFolderPath('MyDocuments')) $nome
        New-Item -ItemType Directory $pedidos -Force | Out-Null
        $atalhos = @(
            @{ Arquivo = Join-Path $desktop "$nome.lnk"; Alvo = $exe },
            @{ Arquivo = Join-Path $menu "$nome.lnk"; Alvo = $exe },
            @{ Arquivo = Join-Path $desktop 'Pedidos (pasta).lnk'; Alvo = $pedidos }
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
    if ($env:CONVERTE_NAO_ABRIR -ne '1') { Start-Process $exe -WorkingDirectory $destino }
    Start-Sleep -Seconds 3
}
catch {
    Write-Host ''
    Write-Host "  Nao deu certo: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '  Confira a internet e tente de novo. Se continuar, mande um print desta tela.' -ForegroundColor Yellow
    if ((Test-Path "$destino.antigo") -and -not (Test-Path $destino)) { Rename-Item "$destino.antigo" $destino }
    Read-Host '  Aperte Enter para fechar'
}
