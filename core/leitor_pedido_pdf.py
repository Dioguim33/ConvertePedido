"""Leitura do pedido do cliente em PDF (gerado pelo sistema de compras do cliente).

Cada sistema tem seu modelo, mas todos trazem uma tabela com cabeçalho: código de barras,
descrição, quantidade e às vezes embalagem, marca e preço. O leitor acha o cabeçalho pelos
nomes das colunas (core/colunas_pdf.py) e lê cada linha de item pela posição das palavras
embaixo de cada título. Exemplos de modelos que ele lê:

  "PEDIDO DE COMPRAS" com Cód.Barra (sistema de compras de supermercado) — Qtd.Ped em embalagens de Emb unidades
  RP One com "Qtde Emb" e "Pr Emb" (rede de lojas) — quantidade em caixas CX/12
  RP One com "Quant" e "Marca" (atacado) — quantidade já em unidades
  ION "PEDIDO DE VENDA" (sistema ION) — descrição quebrada em várias linhas

Modelo que ele não entende sozinho levanta PDFNaoReconhecido, e a tela pede para mapear as
colunas uma vez; o mapeamento fica salvo como perfil (pela assinatura do cabeçalho).

O "PEDIDO DE COMPRAS" com Cód.PLU traz só o código interno da loja, sem código de barras,
e por isso é recusado com uma explicação.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from core.colunas_pdf import (CAMPOS_TEXTO, Coluna, assinatura, chave, coluna_da_palavra, colunas_da_linha,
                              ean_valido, eh_cabecalho, fator_embalagem, numero)
from core.leitor_pedido import ErroPlanilha, ItemPedido
from core.util import formatar_cnpj, normalizar_codigo, normalizar_texto, validar_cnpj

CNPJ = re.compile(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}")
NUMERO_PEDIDO = re.compile(r"num(?:\.|ero do) pedido:\s*(\d+)")
CODIGO_BARRAS = re.compile(r"^\d{8,14}$")
CODIGO_INTERNO = re.compile(r"^\d{4,14}$")
PALAVRAS_TOTAL = {"total", "totais", "geral", "itens", "qtd", "qtde"}


class PDFNaoReconhecido(ErroPlanilha):
    """O leitor não entendeu as colunas; a tela pode pedir para mapear (colunas = cabeçalho provável)."""

    def __init__(self, motivo: str, colunas: list[Coluna] | None = None):
        super().__init__(motivo)
        self.colunas = colunas or []


@dataclass
class PedidoPDF:
    itens: list[ItemPedido]
    cnpj: str = ""       # CNPJ da loja que fez o pedido (o do fornecedor é ignorado)
    numero: str = ""
    modelo: str = ""     # assinatura do cabeçalho
    avisos: list[str] = field(default_factory=list)
    colunas: list[Coluna] = field(default_factory=list)
    topo: list[str] = field(default_factory=list)   # linhas antes da tabela (nome/código do cliente)


@dataclass
class _Linha:
    texto: str
    palavras: list[dict]
    pagina: int
    colunas: list[Coluna] | None = None
    celulas: dict[int, list[dict]] = field(default_factory=dict)
    tipo: str = ""       # item, texto (continuação da descrição), total, outro

    @property
    def top(self) -> float:
        return self.palavras[0]["top"]

    def valor(self, campo: str) -> str:
        return " ".join(w["text"] for i, c in enumerate(self.colunas) if c.campo == campo
                        for w in self.celulas.get(i, []))


def numero_br(texto: str) -> float:
    """'1.770,000' -> 1770.0 ; '6,000' -> 6.0 ; '24' -> 24.0."""
    return numero(texto)


def _linhas(pagina) -> list[tuple[str, list[dict]]]:
    """Agrupa as palavras da página em linhas: [(texto da linha, palavras com posição)]."""
    linhas: list[list[dict]] = []
    for w in sorted(pagina.extract_words(), key=lambda w: (round(w["top"]), w["x0"])):
        if linhas and abs(linhas[-1][0]["top"] - w["top"]) <= 3:
            linhas[-1].append(w)
        else:
            linhas.append([w])
    resultado = []
    for palavras in linhas:
        palavras.sort(key=lambda w: w["x0"])
        resultado.append((" ".join(w["text"] for w in palavras), palavras))
    return resultado


def _cabecalho(palavras: list[dict], perfis: dict[str, list]) -> list[Coluna] | None:
    colunas = colunas_da_linha(palavras)
    campos = perfis.get(assinatura(colunas))
    if campos and len(campos) == len(colunas):
        for c, campo in zip(colunas, campos):
            c.campo = campo
        return colunas
    return colunas if eh_cabecalho(colunas) else None


def _cabecalho_provavel(linhas: list[_Linha]) -> list[Coluna]:
    """Sem cabeçalho reconhecido: a linha de títulos mais provável antes do primeiro código de barras."""
    candidatos = []
    for l in linhas:
        if any(CODIGO_BARRAS.match(w["text"]) for w in l.palavras):
            break
        colunas = colunas_da_linha(l.palavras)
        com_letra = sum(1 for w in l.palavras if re.search(r"[A-Za-z]", w["text"]))
        if len(colunas) >= 3 and com_letra >= len(l.palavras) * 0.8:
            candidatos.append(colunas)
    return candidatos[-1] if candidatos else []


def _classificar(linha: _Linha, campo_codigo: str, campo_qtd: str) -> None:
    linha.celulas = {}
    for w in linha.palavras:
        linha.celulas.setdefault(coluna_da_palavra(w, linha.colunas), []).append(w)
    padrao = CODIGO_BARRAS if campo_codigo == "ean" else CODIGO_INTERNO
    campos = {linha.colunas[i].campo for i in linha.celulas}
    if any(padrao.match(t) for t in linha.valor(campo_codigo).split()):
        linha.tipo = "item"
    elif campos <= set(CAMPOS_TEXTO):
        linha.tipo = "texto"
    elif linha.valor(campo_qtd) and all(chave(w["text"]) in PALAVRAS_TOTAL or not re.search(r"[A-Za-z]", w["text"])
                                        for w in linha.palavras):
        linha.tipo = "total"
    elif not re.search(r"[A-Za-z]", linha.texto):
        linha.tipo = "numeros"   # pedaço de valor quebrado; não separa a descrição do item
    else:
        linha.tipo = "outro"


def _juntar_continuacoes(tabela: list[_Linha]) -> dict[int, list[_Linha]]:
    """Descrição quebrada em várias linhas: cada linha de texto vai para o item mais próximo.

    Só junta texto que encosta num item (sem linha de rodapé ou outra coisa no meio).
    """
    extras: dict[int, list[_Linha]] = {}
    for i, l in enumerate(tabela):
        if l.tipo != "texto":
            continue
        altura = l.palavras[0]["bottom"] - l.palavras[0]["top"]
        vizinhos = []
        for passo in (-1, 1):
            j = i + passo
            while 0 <= j < len(tabela) and tabela[j].pagina == l.pagina and tabela[j].tipo in ("texto", "numeros"):
                j += passo
            if 0 <= j < len(tabela) and tabela[j].pagina == l.pagina and tabela[j].tipo == "item":
                vizinhos.append(j)
        if vizinhos:
            j = min(vizinhos, key=lambda j: abs(tabela[j].top - l.top))
            if abs(tabela[j].top - l.top) <= 3 * altura:
                extras.setdefault(j, []).append(l)
    return extras


def ler_pedido_pdf(caminho, perfis: dict[str, list] | None = None) -> PedidoPDF:
    """perfis: {assinatura do cabeçalho: [campo de cada coluna]} salvos pela tela de mapear colunas."""
    import pdfplumber

    perfis = perfis or {}
    pedido = PedidoPDF(itens=[])
    todas: list[_Linha] = []
    tabela: list[_Linha] = []
    with pdfplumber.open(Path(caminho)) as pdf:
        for n, pagina in enumerate(pdf.pages):
            linhas = [_Linha(texto, palavras, n) for texto, palavras in _linhas(pagina)]
            todas.extend(linhas)
            for linha in linhas:
                normal = normalizar_texto(linha.texto)
                if not pedido.cnpj and "fornecedor" not in normal:
                    for c in CNPJ.findall(linha.texto):
                        if validar_cnpj(c):
                            pedido.cnpj = formatar_cnpj(c)
                            break
                m = NUMERO_PEDIDO.search(normal)
                if m and not pedido.numero:
                    pedido.numero = m.group(1)

            # cabeçalho da tabela nesta página; sem ele, a página continua a tabela da anterior
            inicio, colunas = 0, pedido.colunas or None
            for k, linha in enumerate(linhas):
                achado = _cabecalho(linha.palavras, perfis)
                if achado:
                    inicio, colunas = k + 1, achado
                    if not pedido.colunas:
                        pedido.topo.extend(l.texto for l in linhas[:k])
                    pedido.colunas, pedido.modelo = achado, assinatura(achado)
                    break
            if colunas is None:
                pedido.topo.extend(l.texto for l in linhas)
                continue
            for linha in linhas[inicio:]:
                linha.colunas = colunas
                tabela.append(linha)

    if not pedido.colunas:
        raise PDFNaoReconhecido("Não reconheci a tabela de itens deste PDF.", _cabecalho_provavel(todas))
    campos = {c.campo for c in pedido.colunas}
    if not campos & {"ean", "codigo_interno"}:
        raise PDFNaoReconhecido("Não achei a coluna do código de barras.", pedido.colunas)
    if not campos & {"quantidade", "qtd_embalagens"}:
        raise PDFNaoReconhecido("Não achei a coluna da quantidade.", pedido.colunas)
    campo_codigo = "ean" if "ean" in campos else "codigo_interno"
    campo_qtd = "quantidade" if "quantidade" in campos else "qtd_embalagens"

    for linha in tabela:
        _classificar(linha, campo_codigo, campo_qtd)
    extras = _juntar_continuacoes(tabela)

    itens_linhas = [(i, l) for i, l in enumerate(tabela) if l.tipo == "item"]
    if campo_codigo == "codigo_interno":
        # coluna chamada só "Código": serve se for código de barras de verdade
        # (PLU e códigos internos curtos às vezes têm dígito verificador igual ao EAN-8)
        titulo = next(c.titulo for c in pedido.colunas if c.campo == "codigo_interno")
        codigos = [next(t for t in l.valor(campo_codigo).split() if CODIGO_INTERNO.match(t)) for _, l in itens_linhas]
        validos = [c for c in codigos if len(c) >= 12 and ean_valido(c)]
        if "plu" in chave(titulo) or not codigos or len(validos) < 0.8 * len(codigos):
            raise ErroPlanilha(
                f"Este PDF traz só o código interno da loja ({titulo}), sem código de barras.\n\n"
                "Peça ao comprador para emitir o pedido no modelo com código de barras.")

    soma = 0.0
    total_rodape = None
    nao_lidas = []
    padrao = CODIGO_BARRAS if campo_codigo == "ean" else CODIGO_INTERNO
    for i, linha in enumerate(tabela):
        if linha.tipo == "total":
            try:
                total_rodape = numero(linha.valor(campo_qtd).split()[0])
            except ValueError:
                pass
            continue
        if linha.tipo != "item":
            continue
        codigo = next(t for t in linha.valor(campo_codigo).split() if padrao.match(t))
        try:
            qtd = numero(linha.valor(campo_qtd).split()[0])
        except (ValueError, IndexError):
            nao_lidas.append(linha.texto)
            continue
        soma += qtd
        unidades = qtd
        if campo_qtd == "qtd_embalagens":
            unidades = qtd * (fator_embalagem(linha.valor("embalagem")) or 1)
        partes = sorted([linha] + extras.get(i, []), key=lambda l: l.top)
        desc = " ".join(p.valor("descricao") for p in partes if p.valor("descricao"))
        marca = " ".join(p.valor("marca") for p in partes if p.valor("marca"))
        pedido.itens.append(ItemPedido(
            codigo=normalizar_codigo(codigo), descricao=desc.strip(), complemento="", marca=marca.strip(),
            quantidade=int(unidades) if float(unidades).is_integer() else unidades,
            linha=len(pedido.itens) + 2))

    if not pedido.itens:
        raise PDFNaoReconhecido("Não encontrei nenhum item no PDF.", pedido.colunas)
    if nao_lidas:
        pedido.avisos.append(f"{len(nao_lidas)} linha(s) do PDF não foram lidas, confira:\n" +
                             "\n".join(f"  {l}" for l in nao_lidas[:10]))
    if total_rodape is not None and abs(total_rodape - soma) > 0.001:
        pedido.avisos.append(f"A soma das quantidades ({soma:g}) não bate com o total do PDF "
                             f"({total_rodape:g}). Algum item pode ter ficado de fora.")
    return pedido


def codigo_do_cliente(pedido: PedidoPDF, clientes: list[tuple[str, str]]) -> tuple[str, str] | None:
    """PDF sem CNPJ: procura no topo do PDF o código do cliente da lista ('Mercado Exemplo (201.001)')."""
    def codigos(texto):
        return {t.replace(".", "").lstrip("0") for t in re.findall(r"\d[\d.]{2,}\d", texto)}

    numeros = set().union(*(codigos(l) for l in pedido.topo)) - {pedido.numero}
    achados = [(nome, cnpj) for nome, cnpj in clientes if codigos(nome) & numeros]
    return achados[0] if len(achados) == 1 else None


def salvar_planilha(pedido: PedidoPDF, destino: Path) -> Path:
    """Grava o pedido do PDF numa planilha no formato que o resto do programa lê."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Pedido"
    ws.append(["Codigo de Barras", "Descricao", "Complemento", "Marca", "Quantidade Unitaria", "Valor Unitario"])
    for it in pedido.itens:
        ws.append([it.codigo, it.descricao, it.complemento or None, it.marca or None, it.quantidade, None])
    for letra, largura in zip("ABCDEF", (18, 60, 14, 18, 20, 14)):
        ws.column_dimensions[letra].width = largura
    ws.freeze_panes = "A2"
    wb.save(destino)
    return Path(destino)
