"""Gera a planilha editada (para visualizar) e as planilhas modelo (para o sistema mobile)."""
import math
from dataclasses import dataclass
from pathlib import Path

from core.leitor_pedido import ItemPedido
from core.util import formatar_cnpj, nome_arquivo_seguro, normalizar_texto

MAX_ITENS_POR_MODELO = 100


@dataclass
class LinhaPedido:
    item: ItemPedido
    fator: int = 1               # unidades por embalagem de venda
    qtd_venda: int = 0           # quantidade que vai para o sistema
    conhecido: bool = False      # fator veio da memória?
    qtd_manual: bool = False     # qtd_venda foi digitada à mão

    @property
    def exato(self) -> bool:
        return self.qtd_venda * self.fator == self.item.quantidade

    def recalcular(self) -> None:
        self.qtd_venda = math.ceil(self.item.quantidade / max(self.fator, 1))
        self.qtd_manual = False


def montar_linhas(itens: list[ItemPedido], fatores: dict[str, int]) -> list[LinhaPedido]:
    """Aplica os fatores da memória e ordena por descrição (como ele faz)."""
    linhas = []
    for item in itens:
        fator = fatores.get(item.codigo)
        linha = LinhaPedido(item=item, fator=fator or 1, conhecido=fator is not None)
        linha.recalcular()
        linhas.append(linha)
    # sort é estável: itens com a mesma descrição ficam na ordem original (igual ao Excel)
    linhas.sort(key=lambda l: normalizar_texto(l.item.descricao))
    return linhas


def dividir(lista: list, tamanho: int) -> list[list]:
    return [lista[i:i + tamanho] for i in range(0, len(lista), tamanho)]


def itens_distintos(linhas: list[LinhaPedido]) -> int:
    """Quantas linhas as planilhas modelo terão no total (código repetido vira uma linha só)."""
    return len({l.item.codigo for l in linhas})


def tamanhos_das_partes(total: int, max_itens: int) -> list[int]:
    """Quantos itens cai em cada planilha modelo, ex.: 140 com máx. 70 -> [70, 70]."""
    return [len(parte) for parte in dividir(list(range(total)), max_itens)]


def nomes_saida(cliente: str, data: str) -> tuple[str, str]:
    cliente = nome_arquivo_seguro(cliente) or "Cliente"
    return f"Pedido {cliente} Editada {data}.xlsx", f"Planilha Modelo ION {{n:02d}} {cliente} {data}.xls"


def gerar_editada(linhas: list[LinhaPedido], destino: Path, tamanho_fonte: int = 18) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    wb = Workbook()
    ws = wb.active
    ws.title = "Pedido"
    cabecalho = ["Codigo de Barras", "Qtd Venda", "Descricao", "Complemento", "Marca",
                 "Quantidade Unitaria", "Valor Unitario"]
    ws.append(cabecalho)
    for l in linhas:
        it = l.item
        ws.append([it.codigo, l.qtd_venda, it.descricao, it.complemento or None,
                   it.marca or None, it.quantidade, None])

    fonte = Font(name="Calibri", size=tamanho_fonte, bold=True)
    centro = Alignment(horizontal="center")
    for linha in ws.iter_rows():
        for cel in linha:
            cel.font = fonte
        linha[1].alignment = centro
        linha[5].alignment = centro
    for r in range(1, ws.max_row + 1):
        ws.row_dimensions[r].height = tamanho_fonte * 1.3

    # Largura das colunas pelo maior texto (fonte grande precisa de mais espaço)
    escala = tamanho_fonte / 11
    for i, nome in enumerate(cabecalho, start=1):
        maior = max(len(str(c.value or "")) for c in ws[get_column_letter(i)])
        ws.column_dimensions[get_column_letter(i)].width = min(80, (maior + 2) * escala)

    tabela = Table(displayName="Pedido", ref=f"A1:G{ws.max_row}")
    tabela.tableStyleInfo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
    ws.add_table(tabela)
    ws.freeze_panes = "A2"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    wb.save(destino)
    return destino


def gerar_modelos(linhas: list[LinhaPedido], cnpj: str, pasta: Path, modelo_nome: str,
                  max_itens: int = MAX_ITENS_POR_MODELO) -> list[Path]:
    """Planilhas .xls no layout que o sistema mobile importa:

        A1 CNPJ          | B1 00.000.000/0007-00
        A2 CODEMBALAGEM  | B2 QUANTIDADE
        A3.. código (texto, sem zeros à esquerda) | quantidade de venda
    """
    import xlwt

    # Código repetido no pedido vira uma linha só, somando a quantidade
    agrupado: dict[str, int] = {}
    for l in linhas:
        agrupado[l.item.codigo] = agrupado.get(l.item.codigo, 0) + l.qtd_venda

    caminhos = []
    for n, parte in enumerate(dividir(list(agrupado.items()), max_itens), start=1):
        wb = xlwt.Workbook()
        ws = wb.add_sheet("Plan1")
        ws.write(0, 0, "CNPJ")
        ws.write(0, 1, formatar_cnpj(cnpj))
        ws.write(1, 0, "CODEMBALAGEM")
        ws.write(1, 1, "QUANTIDADE")
        for r, (codigo, qtd) in enumerate(parte, start=2):
            ws.write(r, 0, codigo)
            ws.write(r, 1, qtd)
        ws.col(0).width = 8704
        ws.col(1).width = 4608
        wb.add_sheet("Plan2")
        wb.add_sheet("Plan3")
        caminho = pasta / modelo_nome.format(n=n)
        wb.save(caminho)
        caminhos.append(caminho)
    return caminhos


def gerar_tudo(linhas: list[LinhaPedido], cliente: str, cnpj: str, pasta: Path, data: str,
               tamanho_fonte: int = 18, max_itens: int = MAX_ITENS_POR_MODELO) -> tuple[Path, list[Path]]:
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    nome_editada, nome_modelo = nomes_saida(cliente, data)
    editada = gerar_editada(linhas, pasta / nome_editada, tamanho_fonte)
    modelos = gerar_modelos(linhas, cnpj, pasta, nome_modelo, max_itens)
    return editada, modelos
