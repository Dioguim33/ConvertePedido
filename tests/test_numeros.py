"""Números como aparecem nos PDFs dos sistemas dos clientes."""
from core.colunas_pdf import fator_embalagem
from core.leitor_pedido_pdf import numero_br


def test_numero_br():
    assert numero_br("6,000") == 6
    assert numero_br("1.770,000") == 1770
    assert numero_br("24") == 24
    assert numero_br("$1,111.25") == 1111.25


def test_fator_embalagem():
    assert [fator_embalagem(t) for t in ("12", "CX/12", "FR/15", "12X1", "1X16UN", "2x1", "UN")] == [
        12, 12, 15, 12, 1, 2, None]
