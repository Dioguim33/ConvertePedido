"""Pasta organizada dos pedidos: <base>\\<Cliente>\\<AAAA-MM-DD>."""
from datetime import date
from pathlib import Path

from core.pastas import downloads, guardar_copias, pasta_do_pedido, pasta_pedidos

DIA = date(2026, 12, 19)


def test_cliente_e_data(tmp_path):
    pasta = pasta_do_pedido(tmp_path, "Mercado Exemplo (207.054)", DIA, Path("Pedido Exemplo.xlsx"))
    assert pasta == tmp_path / "Mercado Exemplo (207.054)" / "2026-12-19"
    assert pasta_do_pedido(tmp_path, 'Loja A/B: "1"', DIA, Path("x.xlsx")).parent.name == "Loja A-B- -1-"


def test_segundo_pedido_no_mesmo_dia_e_mesmo_pedido_de_novo(tmp_path):
    baixado = tmp_path / "Downloads" / "Pedido Exemplo.xlsx"
    baixado.parent.mkdir()
    baixado.write_text("pedido")
    base = tmp_path / "Pedidos"

    primeira = pasta_do_pedido(base, "Mercado", DIA, baixado)
    copias = guardar_copias([baixado], primeira)
    assert copias == [primeira / "Pedido Exemplo.xlsx"] and copias[0].read_text() == "pedido"
    assert baixado.exists()                                                   # original fica em Downloads

    assert pasta_do_pedido(base, "Mercado", DIA, baixado) == primeira              # gerar de novo: mesma pasta
    outro = tmp_path / "Downloads" / "Pedido Exemplo (1).xlsx"
    assert pasta_do_pedido(base, "Mercado", DIA, outro).name == "2026-12-19 (2)"   # outro pedido no mesmo dia
    assert guardar_copias([copias[0]], primeira) == copias                    # copiar para ela mesma não quebra


def test_pasta_base():
    assert pasta_pedidos({"pasta_pedidos": r"D:\Pedidos"}) == Path(r"D:\Pedidos")
    assert pasta_pedidos({}).name == "De-Para Pedidos"
    assert downloads().name.lower() in ("downloads", "transferências")
