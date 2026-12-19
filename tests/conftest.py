import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

# pedidos reais de clientes e a lista de clientes não vão para o GitHub (repositório público):
# os testes que dependem deles rodam só no computador onde esses arquivos existem
DADOS_REAIS = all((RAIZ / p).exists() for p in ("exemplos", "modelos", "clientes.txt"))


def pytest_configure(config):
    config.addinivalue_line("markers", "dados_reais: usa exemplos/, modelos/ ou clientes.txt (fora do GitHub)")


def pytest_collection_modifyitems(config, items):
    if DADOS_REAIS:
        return
    pular = pytest.mark.skip(reason="sem os arquivos de clientes reais (não vão para o GitHub)")
    for item in items:
        if item.get_closest_marker("dados_reais"):
            item.add_marker(pular)
