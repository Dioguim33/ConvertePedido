"""Colunas da tabela de um pedido em PDF, reconhecidas pelo nome no cabeçalho.

Cada cliente manda o pedido do sistema dele, e cada sistema chama as colunas de um jeito
("Cód.Barra", "Cod Barras", "COD. BARRAS"...). Aqui ficam os nomes conhecidos de cada campo;
um modelo novo com um nome diferente se resolve acrescentando o nome na lista certa
(ou mapeando as colunas uma vez na tela do programa, que guarda o perfil).
"""
import re
from dataclasses import dataclass

from core.util import normalizar_texto

# campo: nomes como aparecem no cabeçalho, sem acento e sem pontuação
CAMPOS = {
    "ean": ["cod barra", "cod barras", "cod de barras", "codigo de barras", "codigo barras", "codbarras",
            "cod ean", "ean", "gtin"],
    "codigo_interno": ["codigo", "cod", "cod plu", "plu", "cod prod", "cod produto", "cod interno", "cod item",
                       "referencia", "ref"],
    "descricao": ["descricao do produto", "descricao produto", "descricao", "nome do produto", "produto", "mercadoria"],
    "marca": ["marca", "fabricante"],
    "unidade": ["un", "und", "unid", "unidade"],
    "embalagem": ["emb", "embalagem", "embal"],
    "qtd_embalagens": ["qtd ped", "qtde ped", "qtd emb", "qtde emb", "qtd cx", "qtde cx", "qtd", "qtde"],
    "quantidade": ["quant", "quantidade", "quantidade unitaria", "qtd tot", "qtde tot", "qtd un", "qtde un"],
    "preco": ["val negoc", "pr emb", "pr unit", "preco un", "preco unit", "preco unitario", "preco", "vl unit",
              "vlr unit", "valor unitario", "custo"],
    "total": ["tot negoc", "tot tab", "vl total", "vlr total", "valor total", "total"],
}
SINONIMOS = {nome: campo for campo, nomes in CAMPOS.items() for nome in nomes}
MAIOR_SINONIMO = max(len(n.split()) for n in SINONIMOS)

# nomes para a tela de mapear colunas
NOMES_CAMPOS = {
    None: "(ignorar)",
    "ean": "Código de barras",
    "codigo_interno": "Código interno",
    "descricao": "Descrição",
    "marca": "Marca",
    "unidade": "Unidade",
    "embalagem": "Embalagem (12, CX/12, 1X12)",
    "qtd_embalagens": "Qtd em embalagens",
    "quantidade": "Qtd em unidades",
    "preco": "Preço",
    "total": "Total",
}
CAMPOS_TEXTO = ("descricao", "marca")


@dataclass
class Coluna:
    titulo: str
    x0: float
    x1: float
    campo: str | None


def chave(texto) -> str:
    """'Cód.Barra' -> 'cod barra' ; 'QTDE.' -> 'qtde'."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", normalizar_texto(texto)).split())


def _grupos(palavras: list[dict]) -> list[list[dict]]:
    """Junta palavras coladas do cabeçalho ('Qtde Emb', 'Descrição do Produto')."""
    grupos: list[list[dict]] = []
    for w in palavras:
        altura = w["bottom"] - w["top"]
        if grupos and w["x0"] - grupos[-1][-1]["x1"] <= 0.6 * altura:
            grupos[-1].append(w)
        else:
            grupos.append([w])
    return grupos


def colunas_da_linha(palavras: list[dict]) -> list[Coluna]:
    """Lê uma linha como cabeçalho: cada trecho vira uma coluna, com o campo que o nome indica."""
    colunas: list[Coluna] = []
    for grupo in _grupos(palavras):
        chaves = [chave(w["text"]) for w in grupo]
        i = 0
        while i < len(grupo):
            for j in range(min(len(grupo), i + MAIOR_SINONIMO), i, -1):
                campo = SINONIMOS.get(" ".join(c for c in chaves[i:j] if c))
                if campo:
                    break
            else:
                campo, j = None, i + 1
            titulo = " ".join(w["text"] for w in grupo[i:j])
            if campo is None and colunas and colunas[-1].campo is None and i > 0:
                anterior = colunas[-1]   # nome desconhecido de várias palavras: uma coluna só
                anterior.titulo += " " + titulo
                anterior.x1 = grupo[j - 1]["x1"]
            else:
                colunas.append(Coluna(titulo, grupo[i]["x0"], grupo[j - 1]["x1"], campo))
            i = j
    return colunas


def assinatura(colunas: list[Coluna]) -> str:
    """Identifica o modelo de PDF pelo cabeçalho (chave do perfil salvo)."""
    return "|".join(chave(c.titulo) or c.titulo for c in colunas)


def eh_cabecalho(colunas: list[Coluna]) -> bool:
    campos = {c.campo for c in colunas} - {None}
    return "descricao" in campos and len(campos) >= 3 and bool(campos & {"ean", "codigo_interno"})


def coluna_da_palavra(w: dict, colunas: list[Coluna]) -> int:
    """Índice da coluna onde a palavra cai.

    Primeiro pela sobreposição com o título da coluna (números alinhados à direita ficam embaixo
    do título); texto que passa do título (descrição longa) fica na coluna de texto à esquerda.
    """
    melhor, sobra = None, 0.0
    for i, c in enumerate(colunas):
        s = min(w["x1"], c.x1) - max(w["x0"], c.x0)
        if s > sobra:
            melhor, sobra = i, s
    if melhor is not None:
        return melhor
    esquerda = [i for i, c in enumerate(colunas) if c.x0 <= w["x0"]]
    if esquerda and colunas[esquerda[-1]].campo in CAMPOS_TEXTO:
        return esquerda[-1]
    return min(range(len(colunas)),
               key=lambda i: max(colunas[i].x0 - w["x1"], w["x0"] - colunas[i].x1))


def numero(texto: str) -> float:
    """'6,000' -> 6 ; '1.770,000' -> 1770 ; '$1,111.25' -> 1111.25 ; '1.770' -> 1770 ; '8.19' -> 8.19."""
    s = re.sub(r"[^\d.,]", "", texto)
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") == 1 and len(s.split(".")[1]) == 3:
        s = s.replace(".", "")
    return float(s)


def fator_embalagem(texto: str) -> int | None:
    """Unidades por embalagem: '12' -> 12 ; 'CX/12' -> 12 ; '12X1' -> 12 ; '1X16UN' -> 1."""
    t = texto.strip().upper()
    for padrao in (r"^(\d+)$", r"/(\d+)$", r"^(\d+)X"):
        m = re.search(padrao, t)
        if m and int(m.group(1)) > 0:
            return int(m.group(1))
    return None


def ean_valido(codigo: str) -> bool:
    """Confere o dígito verificador de EAN-8/UPC-12/EAN-13/DUN-14."""
    if not codigo.isdigit() or len(codigo) not in (8, 12, 13, 14):
        return False
    corpo, dv = codigo[:-1], int(codigo[-1])
    soma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(corpo)))
    return (10 - soma % 10) % 10 == dv
