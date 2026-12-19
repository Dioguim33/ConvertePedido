"""Memória local (SQLite): fator de embalagem por produto, CNPJ por cliente e colunas de PDF.

Fator = quantas unidades vão em uma embalagem de venda.
1 = vende por unidade; 12 = caixa/dúzia com 12; 6 = caixa com 6; etc.
"""
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from core.util import formatar_cnpj, normalizar_codigo, normalizar_texto


PASTA = "ConvertePedido"
PASTA_ANTIGA = "DeParaPedidos"   # nome do programa até a versão 1.1


def caminho_padrao() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    pasta = base / PASTA
    pasta.mkdir(parents=True, exist_ok=True)
    memoria = pasta / "memoria.db"
    antiga = base / PASTA_ANTIGA / "memoria.db"
    if not memoria.exists() and antiga.exists():
        shutil.copy2(antiga, memoria)   # traz fatores e clientes do nome antigo; a antiga fica de reserva
    return memoria


class Memoria:
    def __init__(self, caminho: Path | str | None = None):
        self.caminho = Path(caminho) if caminho else caminho_padrao()
        self.con = sqlite3.connect(self.caminho)
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS fatores (
                codigo TEXT PRIMARY KEY,
                fator INTEGER NOT NULL,
                descricao TEXT,
                atualizado TEXT
            );
            CREATE TABLE IF NOT EXISTS perfis_pdf (
                assinatura TEXT PRIMARY KEY,
                campos TEXT NOT NULL,
                atualizado TEXT
            );
        """)
        self._preparar_clientes()

    def _preparar_clientes(self):
        """Clientes identificados pelo CNPJ (um cliente pode ter várias lojas/filiais)."""
        colunas = {c[1]: c[5] for c in self.con.execute("PRAGMA table_info(clientes)")}
        if colunas and colunas.get("cnpj") != 1:  # versão antiga: chave era o nome
            with self.con:
                self.con.execute("ALTER TABLE clientes RENAME TO clientes_antigo")
        self.con.execute("""
            CREATE TABLE IF NOT EXISTS clientes (
                cnpj TEXT PRIMARY KEY,
                nome TEXT NOT NULL,
                atualizado TEXT
            )""")
        if colunas and colunas.get("cnpj") != 1:
            with self.con:
                self.con.execute("INSERT OR IGNORE INTO clientes SELECT cnpj, nome, atualizado "
                                 "FROM clientes_antigo WHERE cnpj <> ''")
                self.con.execute("DROP TABLE clientes_antigo")

    def fechar(self):
        self.con.close()

    # ---- fatores -----------------------------------------------------
    def obter_fatores(self, codigos) -> dict[str, int]:
        codigos = list(codigos)
        resultado = {}
        for i in range(0, len(codigos), 500):
            parte = codigos[i:i + 500]
            marcas = ",".join("?" * len(parte))
            for codigo, fator in self.con.execute(
                f"SELECT codigo, fator FROM fatores WHERE codigo IN ({marcas})", parte
            ):
                resultado[codigo] = fator
        return resultado

    def salvar_fatores(self, itens) -> None:
        """itens: iterável de (codigo, fator, descricao)."""
        agora = datetime.now().isoformat(timespec="seconds")
        with self.con:
            self.con.executemany(
                "INSERT INTO fatores (codigo, fator, descricao, atualizado) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(codigo) DO UPDATE SET fator=excluded.fator, "
                "descricao=excluded.descricao, atualizado=excluded.atualizado",
                [(normalizar_codigo(c), int(f), d, agora) for c, f, d in itens if normalizar_codigo(c)],
            )

    def total_fatores(self) -> int:
        return self.con.execute("SELECT COUNT(*) FROM fatores").fetchone()[0]

    # ---- clientes ----------------------------------------------------
    def clientes(self) -> list[tuple[str, str]]:
        """[(nome, cnpj formatado)] em ordem alfabética."""
        return list(self.con.execute("SELECT nome, cnpj FROM clientes ORDER BY nome COLLATE NOCASE, cnpj"))

    def salvar_clientes(self, clientes) -> None:
        """clientes: iterável de (nome, cnpj). Se o CNPJ já existe, atualiza o nome."""
        agora = datetime.now().isoformat(timespec="seconds")
        with self.con:
            self.con.executemany(
                "INSERT INTO clientes (cnpj, nome, atualizado) VALUES (?, ?, ?) "
                "ON CONFLICT(cnpj) DO UPDATE SET nome=excluded.nome, atualizado=excluded.atualizado",
                [(formatar_cnpj(c), n.strip(), agora) for n, c in clientes if n.strip() and c.strip()],
            )

    def salvar_cliente(self, nome: str, cnpj: str) -> None:
        self.salvar_clientes([(nome, cnpj)])

    def importar_clientes(self, caminho) -> tuple[int, list[str]]:
        from core.leitor_clientes import ler_lista_clientes

        clientes, problemas = ler_lista_clientes(caminho)
        self.salvar_clientes(clientes)
        return len(clientes), problemas

    # ---- modelos de PDF ----------------------------------------------
    def perfis_pdf(self) -> dict[str, list]:
        """{assinatura do cabeçalho do PDF: [campo de cada coluna]} mapeados na tela."""
        return {a: json.loads(c) for a, c in self.con.execute("SELECT assinatura, campos FROM perfis_pdf")}

    def salvar_perfil_pdf(self, assinatura: str, campos: list) -> None:
        agora = datetime.now().isoformat(timespec="seconds")
        with self.con:
            self.con.execute(
                "INSERT INTO perfis_pdf (assinatura, campos, atualizado) VALUES (?, ?, ?) "
                "ON CONFLICT(assinatura) DO UPDATE SET campos=excluded.campos, atualizado=excluded.atualizado",
                (assinatura, json.dumps(campos), agora))

    # ---- aprender com planilhas antigas ------------------------------
    def aprender_de_editada(self, caminho) -> int:
        """Lê uma planilha já editada à mão e grava os fatores que ela revela.

        Formato dele: coluna A = código, coluna logo depois = quantidade de venda
        (às vezes sem título), e 'Quantidade Unitaria' = quantidade do cliente.
        Fator = quantidade unitária ÷ quantidade de venda.
        """
        from core.leitor_pedido import abrir_planilha, localizar_colunas

        ws = abrir_planilha(caminho).active
        linhas = list(ws.iter_rows(values_only=True))
        cab = None
        for i, linha in enumerate(linhas[:10]):
            col = localizar_colunas(list(linha))
            if "codigo" in col and "quantidade" in col:
                cab, cols = i, col
                break
        if cab is None:
            raise ValueError("Não encontrei as colunas 'Codigo de Barras' e 'Quantidade Unitaria'.")

        nomes = [normalizar_texto(v) for v in linhas[cab]]
        col_venda = nomes.index("qtd venda") if "qtd venda" in nomes else cols["codigo"] + 1
        col_desc = cols.get("descricao")

        aprendidos = []
        for linha in linhas[cab + 1:]:
            codigo = normalizar_codigo(linha[cols["codigo"]])
            if not codigo.isdigit():
                continue  # linha de título da tabela ou vazia
            try:
                unidades = float(linha[cols["quantidade"]])
                venda = float(linha[col_venda])
            except (TypeError, ValueError, IndexError):
                continue
            if venda <= 0 or unidades <= 0:
                continue
            fator = unidades / venda
            if not fator.is_integer() or fator < 1:
                continue
            desc = str(linha[col_desc] or "") if col_desc is not None else ""
            aprendidos.append((codigo, int(fator), desc))
        self.salvar_fatores(aprendidos)
        return len(aprendidos)
