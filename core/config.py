"""Configurações ajustáveis sem mexer no código (arquivo config.json ao lado do programa)."""
import json
import sys
from pathlib import Path

PADRAO = {
    "max_itens_por_modelo": 100,
    "tamanho_fonte_editada": 18,
    "casas_decimais_preco": 2,
}


def pasta_programa() -> Path:
    if getattr(sys, "frozen", False):  # rodando como .exe (PyInstaller)
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def carregar() -> dict:
    config = dict(PADRAO)
    arquivo = pasta_programa() / "config.json"
    try:
        config.update(json.loads(arquivo.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return config
