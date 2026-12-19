"""Leitura da lista de clientes (nome + CNPJ) em qualquer formato simples.

Aceita .xlsx, .xls, .csv ou .txt, com ou sem cabeçalho. Em cada linha procura
uma célula que seja um CNPJ válido; o nome vem da coluna com cabeçalho de nome
(fantasia, nome, cliente, razão social) ou, sem cabeçalho, do primeiro texto da linha.
"""
import csv
import re
from pathlib import Path

from core.util import apenas_digitos, formatar_cnpj, normalizar_texto, validar_cnpj

CABECALHOS_NOME = ["nome fantasia", "fantasia", "nome", "cliente", "razao social", "razao"]


def _linhas_arquivo(caminho: Path) -> list[list]:
    sufixo = caminho.suffix.lower()
    if sufixo in (".xlsx", ".xlsm"):
        import openpyxl

        ws = openpyxl.load_workbook(caminho, read_only=True, data_only=True).active
        return [list(l) for l in ws.iter_rows(values_only=True)]
    if sufixo == ".xls":
        import xlrd

        s = xlrd.open_workbook(caminho).sheet_by_index(0)
        return [s.row_values(r) for r in range(s.nrows)]
    if sufixo in (".csv", ".txt"):
        bruto = caminho.read_bytes()
        try:
            texto = bruto.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = bruto.decode("cp1252")
        try:
            dialeto = csv.Sniffer().sniff(texto[:4096], delimiters=";,\t|")
            return [l for l in csv.reader(texto.splitlines(), dialeto)]
        except csv.Error:
            # uma coluna só, ou "NOME 00.000.000/0000-00" na mesma linha
            return [[l] for l in texto.splitlines()]
    raise ValueError(f"Formato não suportado: {sufixo}. Use Excel, CSV ou TXT.")


def _cnpj_da_celula(valor) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        # Excel guarda CNPJ como número e perde os zeros à esquerda
        d = str(int(valor)).zfill(14)
    else:
        texto = str(valor)
        m = re.search(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}", texto)
        d = apenas_digitos(m.group(0)) if m else apenas_digitos(texto)
        if 12 <= len(d) < 14 and texto.strip().replace(".0", "").isdigit():
            d = d.zfill(14)
    return formatar_cnpj(d) if validar_cnpj(d) else None


def _coluna_nome(linhas: list[list]) -> int | None:
    for linha in linhas[:5]:
        nomes = [normalizar_texto(v) for v in linha]
        for cab in CABECALHOS_NOME:
            if cab in nomes:
                return nomes.index(cab)
    return None


CNPJ_TEXTO = re.compile(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}")
CODIGO_NA_FRENTE = re.compile(r"^(\d{1,3}\.\d{3}|\d{4,})\s+(.+)$")


def _arrumar_nome(nome: str) -> str:
    """'201.001 Mercado Exemplo' → 'Mercado Exemplo (201.001)': o código vai junto para diferenciar lojas."""
    nome = " ".join(re.sub(r"\(.*?\)", "", nome).split()).strip(" -–;:,")
    m = CODIGO_NA_FRENTE.match(nome)
    return f"{m.group(2)} ({m.group(1)})" if m else nome


CODIGO_NO_FIM = re.compile(r"^(.*?)\s*\((\d{1,3}(?:\.\d{3})+|\d{4,})\)$")


def formatar_codigo(codigo: str) -> str:
    """'207054' → '207.054' (como vem na lista da empresa)."""
    d = apenas_digitos(codigo)
    return f"{int(d):,}".replace(",", ".") if d else ""


def codigo_valido(codigo: str) -> bool:
    """Vazio ou com 4+ dígitos (abaixo disso o código se confunde com o começo do nome no .txt)."""
    texto = str(codigo or "").strip()
    return not texto or (re.fullmatch(r"[\d.]+", texto) is not None and len(apenas_digitos(texto)) >= 4)


def separar_codigo(nome: str) -> tuple[str, str]:
    """'Mercado Exemplo (207.054)' → ('Mercado Exemplo', '207.054')."""
    m = CODIGO_NO_FIM.match(nome.strip())
    return (m.group(1), m.group(2)) if m else (nome.strip(), "")


def juntar_codigo(nome: str, codigo: str) -> str:
    """Nome guardado no programa: o código vai junto para diferenciar lojas da mesma rede."""
    nome = " ".join(nome.split())
    return f"{nome} ({formatar_codigo(codigo)})" if apenas_digitos(codigo) else nome


def buscar_clientes(clientes: list[tuple[str, str]], texto: str) -> list[tuple[str, str]]:
    """Filtra [(nome, cnpj)] por pedaços do nome, do código ou do CNPJ: 'exemplo 207', '207054', '0001-00'."""
    termos = normalizar_texto(texto).split()

    def bate(nome: str, cnpj: str) -> bool:
        nome_n, cnpj_d = normalizar_texto(nome), apenas_digitos(cnpj)
        codigo_d = apenas_digitos(separar_codigo(nome)[1])
        return all(t in nome_n or (apenas_digitos(t) and (apenas_digitos(t) in cnpj_d or apenas_digitos(t) in codigo_d))
                   for t in termos)

    return [(n, c) for n, c in clientes if bate(n, c)]


def salvar_no_txt(caminho, nome: str, codigo: str, cnpj: str) -> None:
    """Grava o cliente no clientes.txt, no mesmo formato da lista (código e nome numa linha, CNPJ na de baixo).

    Se o CNPJ já está no arquivo, troca o cadastro antigo no mesmo lugar; senão, acrescenta no fim.
    """
    caminho = Path(caminho)
    linhas, codificacao, quebra = [], "utf-8", "\n"
    if caminho.exists():
        bruto = caminho.read_bytes()
        try:
            texto = bruto.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto, codificacao = bruto.decode("cp1252"), "cp1252"
        quebra = "\r\n" if "\r\n" in texto else "\n"
        linhas = texto.splitlines()

    cabeca = f"{formatar_codigo(codigo)} {' '.join(nome.split())}".strip()
    cnpj = formatar_cnpj(cnpj)
    for i, linha in enumerate(linhas):
        m = CNPJ_TEXTO.search(linha)
        if not m or apenas_digitos(m.group(0)) != apenas_digitos(cnpj):
            continue
        if linha[:m.start()].strip():         # nome e CNPJ na mesma linha
            linhas[i] = f"{cabeca} {cnpj}"
        elif i > 0 and linhas[i - 1].strip() and not CNPJ_TEXTO.search(linhas[i - 1]):
            linhas[i - 1], linhas[i] = cabeca, cnpj
        else:
            linhas[i:i + 1] = [cabeca, cnpj]
        break
    else:
        while linhas and not linhas[-1].strip():
            linhas.pop()
        linhas += (["", cabeca, cnpj] if linhas else [cabeca, cnpj])
    caminho.write_bytes((quebra.join(linhas) + quebra).encode(codificacao))


def ler_lista_clientes(caminho) -> tuple[list[tuple[str, str]], list[str]]:
    """Devolve ([(nome, cnpj formatado)], [linhas que tinham algo mas não deram certo]).

    Também aceita o formato de mensagem, com o nome numa linha e o CNPJ na de baixo:
        201.001 Mercado Exemplo
        00.000.000/0001-00
    """
    linhas = _linhas_arquivo(Path(caminho))
    col_nome = _coluna_nome(linhas)
    clientes: dict[str, str] = {}
    problemas = []
    texto_anterior = ""  # última linha com texto e sem CNPJ (nome no formato de mensagem)
    for numero, linha in enumerate(linhas, start=1):
        celulas = [c for c in linha if c not in (None, "")]
        if not celulas:
            continue
        cnpj, idx_cnpj = None, None
        for i, valor in enumerate(linha):
            cnpj = _cnpj_da_celula(valor)
            if cnpj:
                idx_cnpj = i
                break
        if not cnpj:
            if any(len(apenas_digitos(c)) >= 11 for c in celulas):
                problemas.append(f"Linha {numero}: CNPJ inválido ({' | '.join(map(str, celulas))})")
            texto_anterior = " ".join(str(c) for c in celulas)
            continue  # cabeçalho, título de grupo ou nome no formato de mensagem

        nome = ""
        if col_nome is not None and col_nome < len(linha):
            nome = str(linha[col_nome] or "").strip()
        if not nome:
            for i, valor in enumerate(linha):
                texto = str(valor or "").strip()
                if i != idx_cnpj and texto and re.search(r"[A-Za-zÀ-ÿ]", texto):
                    nome = texto
                    break
        if not nome:
            # nome e CNPJ na mesma célula: "SUPER X 00.000.000/0007-00" (observação entre parênteses é ignorada)
            sobra = _arrumar_nome(CNPJ_TEXTO.sub("", str(linha[idx_cnpj])))
            nome = sobra if re.search(r"[A-Za-zÀ-ÿ]", sobra) else texto_anterior
        texto_anterior = ""
        nome = _arrumar_nome(nome)
        if not nome:
            problemas.append(f"Linha {numero}: CNPJ {cnpj} sem nome")
            continue
        clientes[cnpj] = nome
    return [(nome, cnpj) for cnpj, nome in clientes.items()], problemas
