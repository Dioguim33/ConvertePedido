"""Coloca os preços do PDF no arquivo original do cliente (o de-para do pedido)."""
import math
from copy import copy
from dataclasses import dataclass
from pathlib import Path

from core.leitor_pdf import ResultadoPDF
from core.leitor_pedido import abrir_planilha, encontrar_cabecalho, ler_pedido
from core.util import normalizar_texto

OK = "OK"
SEM_PRODUTO = "SEM PRODUTO"


@dataclass
class LinhaRelatorio:
    codigo: str
    descricao: str
    complemento: str
    qtd_cliente: float
    fator: int
    qtd_pdf: float | None
    preco_pdf: float | None
    preco_unitario: float | None
    status: str
    observacao: str = ""


@dataclass
class Relatorio:
    linhas: list[LinhaRelatorio]
    avisos: list[str]
    arquivo: Path
    sem_fator: int = 0   # produtos que não estavam na memória (considerados unidade)

    @property
    def com_preco(self) -> int:
        return sum(1 for l in self.linhas if l.preco_unitario is not None)

    @property
    def sem_produto(self) -> int:
        return sum(1 for l in self.linhas if l.status == SEM_PRODUTO)

    @property
    def para_conferir(self) -> int:
        return sum(1 for l in self.linhas if l.observacao)


def ordenar_por_descricao(ws, linha_cab: int, col_descricao: int) -> None:
    """Reordena as linhas abaixo do cabeçalho pelo nome do produto.

    Cada linha muda de lugar inteira (valores e formatação); linhas sem descrição vão para o fim.
    O sort é estável: descrições iguais ficam na ordem original, como no Excel.
    """
    primeira, ultima = linha_cab + 1, ws.max_row
    if ultima <= primeira:
        return
    largura = ws.max_column
    copia = [
        [(c.value, copy(c._style)) for c in linha]
        for linha in ws.iter_rows(min_row=primeira, max_row=ultima, max_col=largura)
    ]
    copia.sort(key=lambda celulas: (
        not celulas[col_descricao][0],
        normalizar_texto(celulas[col_descricao][0]),
    ))
    for r, celulas in enumerate(copia, start=primeira):
        for c, (valor, estilo) in enumerate(celulas, start=1):
            cel = ws.cell(row=r, column=c)
            cel.value = valor
            cel._style = estilo


def aplicar_precos(original: Path, pdf: ResultadoPDF, obter_fatores, destino: Path,
                   casas_decimais: int = 2) -> Relatorio:
    """Preço unitário = PREÇO UN. do PDF ÷ fator (quantas unidades tem a embalagem vendida).

    obter_fatores: função que recebe os códigos e devolve {codigo: fator} (ex.: Memoria.obter_fatores).
    """
    itens = ler_pedido(original)
    fatores = obter_fatores([i.codigo for i in itens])
    wb = abrir_planilha(original)
    ws = wb.active
    linha_cab, col = encontrar_cabecalho(ws)
    if "valor_unitario" not in col:
        raise ValueError("A planilha do cliente não tem a coluna 'Valor Unitario'.")
    col_preco = col["valor_unitario"] + 1  # openpyxl conta colunas a partir de 1

    linhas = []
    avisos = list(pdf.avisos)
    usados = set()
    for item in itens:
        fator = fatores.get(item.codigo, 1)
        achado = pdf.itens.get(item.codigo)
        if not achado:
            linhas.append(LinhaRelatorio(item.codigo, item.descricao, item.complemento,
                                         item.quantidade, fator, None, None, None, SEM_PRODUTO))
            continue

        usados.add(item.codigo)
        preco_unit = round(achado.preco / fator, casas_decimais)
        ws.cell(row=item.linha, column=col_preco, value=preco_unit)

        obs = []
        esperado = math.ceil(item.quantidade / fator)
        if achado.quantidade != esperado:
            obs.append(f"Qtd no PDF ({achado.quantidade:g}) diferente da enviada ({esperado})")
        fe = achado.fator_embalagem
        if fe and fe > 1 and fe != fator:
            obs.append(f"Embalagem no PDF é {achado.embalagem}, fator usado {fator}")
        linhas.append(LinhaRelatorio(item.codigo, item.descricao, item.complemento, item.quantidade,
                                     fator, achado.quantidade, achado.preco, preco_unit, OK, "; ".join(obs)))

    sobrando = [c for c in pdf.itens if c not in usados]
    if sobrando:
        avisos.append(f"{len(sobrando)} código(s) do PDF não estão no pedido do cliente: {', '.join(sobrando)}")

    ordenar_por_descricao(ws, linha_cab, col["descricao"])
    wb.save(destino)
    linhas.sort(key=lambda l: normalizar_texto(l.descricao))  # mesma ordem da planilha editada
    sem_fator = len({i.codigo for i in itens} - fatores.keys())
    return Relatorio(linhas, avisos, Path(destino), sem_fator)
