"""Leitura da planilha de pedido que vem do sistema do cliente."""
from dataclasses import dataclass
from pathlib import Path

from core.util import normalizar_codigo, normalizar_texto

# Nomes aceitos para cada coluna (comparados sem acento e em minúsculas).
# O primeiro nome que bater exatamente ganha; depois tenta "contém".
COLUNAS = {
    "codigo": ["codigo de barras", "cod barras", "cod. barras", "ean", "gtin", "codembalagem"],
    "descricao": ["descricao", "descricao do produto", "produto"],
    "complemento": ["complemento"],
    "marca": ["marca"],
    "quantidade": ["quantidade unitaria", "quantidade", "qtde", "qtd"],
    "valor_unitario": ["valor unitario"],
}
OBRIGATORIAS = ("codigo", "descricao", "quantidade")


class ErroPlanilha(Exception):
    pass


@dataclass
class ItemPedido:
    codigo: str          # normalizado, sem zeros à esquerda
    descricao: str
    complemento: str
    marca: str
    quantidade: float    # quantidade em unidades, como o cliente pediu
    linha: int           # linha no arquivo original (para gravar o preço depois)


def localizar_colunas(cabecalho: list) -> dict[str, int]:
    """Recebe os valores da linha de cabeçalho e devolve {campo: índice da coluna}."""
    nomes = [normalizar_texto(v) for v in cabecalho]
    achadas: dict[str, int] = {}
    for campo, apelidos in COLUNAS.items():
        for apelido in apelidos:
            if apelido in nomes:
                achadas[campo] = nomes.index(apelido)
                break
        else:
            for apelido in apelidos:
                idx = next((i for i, n in enumerate(nomes) if n.startswith(apelido)), None)
                if idx is not None:
                    achadas[campo] = idx
                    break
    return achadas


def abrir_planilha(caminho: Path):
    import openpyxl

    caminho = Path(caminho)
    if caminho.suffix.lower() not in (".xlsx", ".xlsm"):
        raise ErroPlanilha(f"Formato não suportado: {caminho.suffix}. Use arquivos .xlsx.")
    return openpyxl.load_workbook(caminho)


def encontrar_cabecalho(ws, max_linhas: int = 10) -> tuple[int, dict[str, int]]:
    """Procura nas primeiras linhas a que tem os cabeçalhos obrigatórios."""
    for numero, linha in enumerate(ws.iter_rows(max_row=max_linhas, values_only=True), start=1):
        colunas = localizar_colunas(list(linha))
        if all(c in colunas for c in OBRIGATORIAS):
            return numero, colunas
    raise ErroPlanilha(
        "Não encontrei as colunas de código de barras, descrição e quantidade "
        "nas primeiras linhas da planilha."
    )


def ler_pedido(caminho) -> list[ItemPedido]:
    wb = abrir_planilha(caminho)
    ws = wb.active
    linha_cab, col = encontrar_cabecalho(ws)

    def valor(linha, campo):
        idx = col.get(campo)
        if idx is None or idx >= len(linha):
            return None
        return linha[idx]

    itens = []
    for numero, linha in enumerate(ws.iter_rows(min_row=linha_cab + 1, values_only=True), start=linha_cab + 1):
        codigo = normalizar_codigo(valor(linha, "codigo"))
        qtd = valor(linha, "quantidade")
        if not codigo or qtd in (None, ""):
            continue
        try:
            qtd = float(qtd)
        except (TypeError, ValueError):
            continue
        if qtd <= 0:
            continue
        itens.append(ItemPedido(
            codigo=codigo,
            descricao=str(valor(linha, "descricao") or "").strip(),
            complemento=str(valor(linha, "complemento") or "").strip(),
            marca=str(valor(linha, "marca") or "").strip(),
            quantidade=int(qtd) if qtd.is_integer() else qtd,
            linha=numero,
        ))
    if not itens:
        raise ErroPlanilha("A planilha não tem nenhum item com código e quantidade.")
    return itens
