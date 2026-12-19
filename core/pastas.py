"""Onde os pedidos ficam guardados: Documentos\\De-Para Pedidos\\<Cliente>\\<AAAA-MM-DD>\\.

Ele baixa tudo pelo WhatsApp Web (pasta Downloads); o programa copia o pedido para a pasta
organizada e grava lá as planilhas geradas e a planilha com preço.
"""
import shutil
import sys
from datetime import date
from itertools import count
from pathlib import Path

from core.util import nome_arquivo_seguro

NOME_PASTA = "De-Para Pedidos"
# pastas do Windows (o OneDrive pode mudar Documentos de lugar; pergunta ao Windows onde está)
DOCUMENTOS = "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}"
DOWNLOADS = "{374DE290-123F-4565-9164-39C4925E467B}"


def pasta_do_windows(guid: str, reserva: str) -> Path:
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            from uuid import UUID

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]

            u = UUID(guid)
            g = GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            caminho = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(caminho)) == 0:
                resultado = Path(caminho.value)
                ctypes.windll.ole32.CoTaskMemFree(caminho)
                return resultado
        except (OSError, AttributeError, ValueError):
            pass
    return Path.home() / reserva


def downloads() -> Path:
    return pasta_do_windows(DOWNLOADS, "Downloads")


def pasta_pedidos(config: dict) -> Path:
    """config.json pode trocar o lugar ("pasta_pedidos"); o padrão é Documentos\\De-Para Pedidos."""
    escolhida = str(config.get("pasta_pedidos") or "").strip()
    return Path(escolhida) if escolhida else pasta_do_windows(DOCUMENTOS, "Documents") / NOME_PASTA


def pasta_do_pedido(base: Path, cliente: str, dia: date, original: Path) -> Path:
    """<base>\\<Cliente>\\<AAAA-MM-DD>. Outro pedido do mesmo cliente no mesmo dia vai para '(2)', '(3)'...;
    gerar de novo o mesmo pedido (mesmo arquivo original) usa a mesma pasta."""
    pasta_cliente = Path(base) / (nome_arquivo_seguro(cliente) or "Sem cliente")
    for n in count(1):
        pasta = pasta_cliente / (dia.isoformat() if n == 1 else f"{dia.isoformat()} ({n})")
        if not pasta.exists() or (pasta / Path(original).name).exists():
            return pasta
    raise AssertionError("inalcançável")


def guardar_copias(arquivos, pasta: Path) -> list[Path]:
    """Copia o que o cliente mandou (planilha e/ou PDF) para a pasta do pedido; o original fica onde está."""
    pasta.mkdir(parents=True, exist_ok=True)
    copias = []
    for arquivo in arquivos:
        arquivo = Path(arquivo)
        destino = pasta / arquivo.name
        if arquivo.exists() and arquivo.resolve() != destino.resolve():
            shutil.copy2(arquivo, destino)
        copias.append(destino)
    return copias
