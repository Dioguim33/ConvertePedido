"""Atualização pelo GitHub: compara a versão instalada com a última publicada e roda o instalador.

O instalador (instalar.ps1) é o mesmo da primeira instalação: fecha o programa, baixa a versão,
troca os arquivos sem apagar clientes.txt/config.json e abre de novo. Ele é baixado de dentro da
versão publicada (Releases), não da branch main: só o que foi lançado de propósito chega ao usuário.
"""
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from core.versao import REPOSITORIO, VERSAO

URL_ULTIMA = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"


def numero(versao: str) -> tuple[int, ...]:
    """'v1.10.2' → (1, 10, 2), para comparar 1.10 > 1.9 direito."""
    return tuple(int(n) for n in re.findall(r"\d+", versao)[:3])


def ultima_versao(timeout: float = 6) -> str | None:
    """Última versão publicada, ou None sem internet / sem nenhuma versão publicada."""
    pedido = urllib.request.Request(URL_ULTIMA, headers={"User-Agent": "ConvertePedido",
                                                         "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
            return json.load(resposta)["tag_name"].lstrip("vV")
    except (OSError, ValueError, KeyError):
        return None


def tem_nova(ultima: str | None, atual: str = VERSAO) -> bool:
    return bool(ultima) and numero(ultima) > numero(atual)


def instalado() -> bool:
    """Só o programa gerado (.exe) se atualiza; rodando pelo código-fonte, quem atualiza é o git."""
    return bool(getattr(sys, "frozen", False))


def url_instalador(versao: str) -> str:
    return f"https://github.com/{REPOSITORIO}/releases/download/v{versao}/instalar.ps1"


def comando_atualizar(pasta: Path, versao: str) -> list[str]:
    destino = str(pasta).replace("'", "''")
    script = ("[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; "
              f"$env:CONVERTE_DESTINO = '{destino}'; $env:CONVERTE_VERSAO = '{versao}'; Start-Sleep -Seconds 2; "
              f"iex ((New-Object Net.WebClient).DownloadString('{url_instalador(versao)}'))")
    return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script]


def iniciar_atualizacao(pasta: Path, versao: str) -> None:
    """Abre o PowerShell com o instalador da versão nova; o programa fecha logo depois para liberar os arquivos."""
    subprocess.Popen(comando_atualizar(pasta, versao), creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
