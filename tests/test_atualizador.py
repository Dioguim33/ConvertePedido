"""Comparação de versões e comando que chama o instalador."""
from pathlib import Path

from core.atualizador import comando_atualizar, numero, tem_nova


def test_compara_versoes():
    assert numero("v1.10.2") == (1, 10, 2)
    assert tem_nova("1.2.0", "1.1.0") and tem_nova("v1.10.0", "1.9.9")
    assert not tem_nova("1.1.0", "1.1.0") and not tem_nova("1.0.9", "1.1.0")
    assert not tem_nova(None, "1.1.0")


def test_comando_instala_na_pasta_atual():
    cmd = comando_atualizar(Path(r"C:\Users\Zé D'Ávila\Programas\DeParaPedidos"))
    assert cmd[:5] == ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command"]
    assert "$env:DEPARA_DESTINO = 'C:\\Users\\Zé D''Ávila\\Programas\\DeParaPedidos'" in cmd[5]   # aspas escapadas
    assert cmd[5].endswith("instalar.ps1' | iex")
