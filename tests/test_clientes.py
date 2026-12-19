"""Importação da lista de clientes em formatos variados (nomes e CNPJs fictícios)."""
import sqlite3

from openpyxl import Workbook

from core.leitor_clientes import (buscar_clientes, codigo_valido, juntar_codigo, ler_lista_clientes, salvar_no_txt,
                                  separar_codigo)
from core.memoria import Memoria
from core.util import apenas_digitos, formatar_cnpj


def cnpj_valido(base12: str) -> str:
    def dv(base, pesos):
        resto = sum(int(n) * p for n, p in zip(base, pesos)) % 11
        return "0" if resto < 2 else str(11 - resto)

    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d = base12 + dv(base12, p1)
    return d + dv(d, [6] + p1)


LOJA_07 = formatar_cnpj(cnpj_valido("112223330007"))
LOJA_01 = formatar_cnpj(cnpj_valido("112223330001"))
LOJA_05 = formatar_cnpj(cnpj_valido("112223330005"))
ATACADO = formatar_cnpj(cnpj_valido("445556660001"))
IRMAOS = formatar_cnpj(cnpj_valido("778889990001"))
COM_ZERO = cnpj_valido("012345670001")  # começa com zero: Excel perde se guardar como número


def test_excel_com_cabecalho_e_cnpj_numerico(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.append(["Código", "Razão Social", "CNPJ", "Cidade"])
    ws.append([1, "Super Supermercado Loja 7", LOJA_07, "Goiânia"])
    ws.append([2, "Mercado Zero", int(COM_ZERO), "Anápolis"])
    ws.append([3, "Cliente Errado", "11.111.111/1111-11", "X"])
    caminho = tmp_path / "clientes.xlsx"
    wb.save(caminho)

    clientes, problemas = ler_lista_clientes(caminho)
    assert ("Super Supermercado Loja 7", LOJA_07) in clientes
    assert ("Mercado Zero", formatar_cnpj(COM_ZERO)) in clientes
    assert len(clientes) == 2
    assert len(problemas) == 1 and "inválido" in problemas[0]


def test_csv_ponto_e_virgula_sem_cabecalho(tmp_path):
    caminho = tmp_path / "clientes.csv"
    caminho.write_text(f"{apenas_digitos(LOJA_07)};Super Loja 7\n{LOJA_01};Super Loja 1\n", encoding="cp1252")
    clientes, problemas = ler_lista_clientes(caminho)
    assert sorted(clientes) == [("Super Loja 1", LOJA_01), ("Super Loja 7", LOJA_07)]
    assert problemas == []


def test_txt_nome_e_cnpj_na_mesma_linha(tmp_path):
    caminho = tmp_path / "clientes.txt"
    caminho.write_text(f"SUPER SUPERMERCADO - {LOJA_07}\n\nMERCADINHO JOÃO {LOJA_01}\n", encoding="utf-8")
    clientes, _ = ler_lista_clientes(caminho)
    assert sorted(clientes) == [("MERCADINHO JOÃO", LOJA_01), ("SUPER SUPERMERCADO", LOJA_07)]


def test_formato_mensagem_com_grupos_e_observacao(tmp_path):
    """Nome numa linha, CNPJ na de baixo, títulos de grupo no meio (como a lista que a empresa manda)."""
    caminho = tmp_path / "clientes.txt"
    caminho.write_text(f"Rede Exemplo\n\nLojas:\n\n201.001 Mercado Exemplo\n{LOJA_01}\n\n"
                       f"201.005 Mercado Exemplo\n{LOJA_05} ( Loja será inaugurada em março)\n\n"
                       f"Outros:\n\n93.884 Três Irmãos\n{IRMAOS}\n", encoding="utf-8")
    clientes, problemas = ler_lista_clientes(caminho)
    assert problemas == []
    assert sorted(clientes) == [("Mercado Exemplo (201.001)", LOJA_01), ("Mercado Exemplo (201.005)", LOJA_05),
                                ("Três Irmãos (93.884)", IRMAOS)]


def test_memoria_varias_lojas_do_mesmo_cliente(tmp_path):
    m = Memoria(tmp_path / "m.db")
    m.salvar_clientes([("Super", LOJA_07), ("Super", LOJA_01)])
    m.salvar_cliente("Super Loja 7", LOJA_07.replace(".", ""))  # mesmo CNPJ: atualiza o nome
    assert m.clientes() == [("Super", LOJA_01), ("Super Loja 7", LOJA_07)]
    m.fechar()


def test_migra_memoria_da_versao_anterior(tmp_path):
    caminho = tmp_path / "antigo.db"
    con = sqlite3.connect(caminho)
    con.execute("CREATE TABLE clientes (nome TEXT PRIMARY KEY, cnpj TEXT, atualizado TEXT)")
    con.execute("INSERT INTO clientes VALUES ('Mercado Exemplo', ?, '2026-11-14')", (LOJA_07,))
    con.commit()
    con.close()

    m = Memoria(caminho)
    assert m.clientes() == [("Mercado Exemplo", LOJA_07)]
    m.salvar_cliente("Super Loja 1", LOJA_01)
    assert len(m.clientes()) == 2
    m.fechar()


def test_nome_e_codigo_separados():
    assert separar_codigo("Mercado Exemplo (207.054)") == ("Mercado Exemplo", "207.054")
    assert separar_codigo("Mercado Exemplo") == ("Mercado Exemplo", "")
    assert juntar_codigo("Mercado  Exemplo", "207054") == "Mercado Exemplo (207.054)"
    assert juntar_codigo("Loja", "") == "Loja"
    assert codigo_valido("") and codigo_valido("207.054") and codigo_valido("2070")
    assert not codigo_valido("12") and not codigo_valido("20a.054")


def test_cliente_novo_vai_para_o_txt_e_e_lido_de_volta(tmp_path):
    lista = tmp_path / "clientes.txt"
    lista.write_text(f"Rede Exemplo\n\nLojas:\n\n201.001 Mercado Exemplo\n{LOJA_01}\n", encoding="utf-8")
    salvar_no_txt(lista, "Super Loja 7", "207054", apenas_digitos(LOJA_07))
    assert lista.read_text(encoding="utf-8").endswith(f"{LOJA_01}\n\n207.054 Super Loja 7\n{LOJA_07}\n")

    salvar_no_txt(lista, "Super Loja Sete", "207.054", LOJA_07)   # mesmo CNPJ: troca no lugar
    texto = lista.read_text(encoding="utf-8")
    assert "Super Loja 7" not in texto and texto.count(LOJA_07) == 1

    clientes, problemas = ler_lista_clientes(lista)
    assert sorted(clientes) == [("Mercado Exemplo (201.001)", LOJA_01), ("Super Loja Sete (207.054)", LOJA_07)]
    assert problemas == []


def test_txt_novo_e_cnpj_com_observacao(tmp_path):
    lista = tmp_path / "clientes.txt"
    salvar_no_txt(lista, "Mercado Zero", "", COM_ZERO)
    assert lista.read_text(encoding="utf-8") == f"Mercado Zero\n{formatar_cnpj(COM_ZERO)}\n"

    lista.write_text(f"201.005 Mercado Exemplo\n{LOJA_05} ( Loja nova)\n", encoding="utf-8")
    salvar_no_txt(lista, "Mercado Exemplo Centro", "201005", LOJA_05)
    assert ler_lista_clientes(lista)[0] == [("Mercado Exemplo Centro (201.005)", LOJA_05)]


def test_busca_por_nome_codigo_ou_cnpj():
    clientes = [("Atacado Modelo (118.011)", ATACADO), ("Mercado Exemplo (201.001)", LOJA_01),
                ("Mercado Exemplo (207.054)", LOJA_07), ("Três Irmãos (93.884)", IRMAOS)]
    assert buscar_clientes(clientes, "") == clientes
    assert buscar_clientes(clientes, "mercado exemplo") == clientes[1:3]
    assert buscar_clientes(clientes, "207") == [clientes[2]]
    assert buscar_clientes(clientes, "207054") == [clientes[2]]          # código sem o ponto
    assert buscar_clientes(clientes, LOJA_07[-7:]) == [clientes[2]]      # pedaço do CNPJ ('0007-xx')
    assert buscar_clientes(clientes, LOJA_07) == [clientes[2]]           # CNPJ inteiro colado
    assert buscar_clientes(clientes, "exemplo 201") == [clientes[1]]
    assert buscar_clientes(clientes, "tres") == [clientes[3]]            # sem acento
    assert buscar_clientes(clientes, "padaria") == []
