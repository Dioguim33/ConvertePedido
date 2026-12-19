"""Data digitada à mão no campo com calendário."""
from datetime import date

from gui.calendario import ler_data

HOJE = date(2026, 12, 19)


def test_formatos_aceitos():
    assert ler_data("19/12/2026", HOJE) == date(2026, 12, 19)
    assert ler_data("5-1-27", HOJE) == date(2027, 1, 5)
    assert ler_data("19/12", HOJE) == date(2026, 12, 19)
    assert ler_data(" 19-12 ", HOJE) == date(2026, 12, 19)
    assert ler_data("19.12.2026", HOJE) == date(2026, 12, 19)


def test_datas_invalidas():
    assert ler_data("31/02", HOJE) is None
    assert ler_data("amanhã", HOJE) is None
    assert ler_data("", HOJE) is None
