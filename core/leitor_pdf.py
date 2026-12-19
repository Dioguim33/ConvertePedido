"""Leitura do PDF de pedido que o sistema mobile (ION) devolve com os preços.

Cada item aparece numa linha assim (a descrição pode quebrar em várias linhas):
    # COD. DESCRIÇÃO EMBALAGEM COD.BARRAS QTDE. PREÇO UN. PREÇO
    8 119486 ACETONA FARMAX 24X200ML 7896902209176 1 $103.90 $103.90

O que importa é o trecho "EMBALAGEM CODBARRAS QTDE $PREÇO_UN", que é sempre contínuo.
No final vem "Total <qtde> $<valor>", usado para conferir se nada ficou de fora.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from core.util import converter_numero, normalizar_codigo

ITEM = re.compile(
    r"(?:(?P<emb>\S+)[ \t]+)?(?<!\d)(?P<cod>\d{8,14})[ \t]+(?P<qtd>\d+(?:[.,]\d+)?)[ \t]+R?\$[ \t]*(?P<preco>[\d.,]+)"
)
TOTAL = re.compile(r"Total[ \t]+(?P<qtd>[\d.,]+)[ \t]+R?\$[ \t]*(?P<valor>[\d.,]+)")
NUMERO_PEDIDO = re.compile(r"Pedido:\s*(\d+)")
EMBALAGEM_FATOR = re.compile(r"^(\d+)X", re.IGNORECASE)


@dataclass
class ItemPDF:
    codigo: str
    quantidade: float
    preco: float           # preço da embalagem de venda (PREÇO UN. no PDF)
    embalagem: str         # ex.: "24X200ML", "1X8UN"

    @property
    def fator_embalagem(self) -> int | None:
        m = EMBALAGEM_FATOR.match(self.embalagem or "")
        return int(m.group(1)) if m else None


@dataclass
class ResultadoPDF:
    itens: dict[str, ItemPDF] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)
    pedidos: list[str] = field(default_factory=list)


def ler_texto(caminho: Path) -> str:
    import pdfplumber

    with pdfplumber.open(caminho) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def interpretar_texto(texto: str, nome: str, resultado: ResultadoPDF) -> None:
    m = NUMERO_PEDIDO.search(texto)
    if m:
        resultado.pedidos.append(m.group(1))

    soma_qtd = soma_valor = 0.0
    encontrados = 0
    for m in ITEM.finditer(texto):
        codigo = normalizar_codigo(m["cod"])
        qtd = converter_numero(m["qtd"])
        preco = converter_numero(m["preco"])
        emb = m["emb"] or ""
        if emb.isdigit():  # pegou o COD. interno, não a embalagem
            emb = ""
        soma_qtd += qtd
        soma_valor += qtd * preco
        encontrados += 1

        existente = resultado.itens.get(codigo)
        if existente:
            if abs(existente.preco - preco) > 0.005:
                resultado.avisos.append(
                    f"{nome}: código {codigo} aparece com preços diferentes "
                    f"({existente.preco:.2f} e {preco:.2f}); usei {existente.preco:.2f}."
                )
            existente.quantidade += qtd
        else:
            resultado.itens[codigo] = ItemPDF(codigo, qtd, preco, emb)

    if encontrados == 0:
        resultado.avisos.append(f"{nome}: nenhum item encontrado. O PDF é do sistema ION?")
        return

    t = TOTAL.search(texto)
    if not t:
        resultado.avisos.append(f"{nome}: não achei a linha 'Total' para conferir a leitura.")
        return
    total_qtd = converter_numero(t["qtd"])
    total_valor = converter_numero(t["valor"])
    if abs(total_qtd - soma_qtd) > 0.001 or abs(total_valor - soma_valor) > 0.05:
        resultado.avisos.append(
            f"{nome}: ATENÇÃO, a soma lida ({soma_qtd:g} itens, ${soma_valor:,.2f}) não bate com o "
            f"Total do PDF ({total_qtd:g} itens, ${total_valor:,.2f}). Algum item pode ter ficado de fora."
        )


def ler_pdfs(caminhos) -> ResultadoPDF:
    resultado = ResultadoPDF()
    for caminho in caminhos:
        caminho = Path(caminho)
        interpretar_texto(ler_texto(caminho), caminho.name, resultado)
    return resultado
