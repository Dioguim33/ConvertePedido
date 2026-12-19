"""Comparação de versões e comando que chama o instalador da versão publicada."""
from pathlib import Path

from core.atualizador import comando_atualizar, numero, tem_nova, url_instalador


def test_compara_versoes():
    assert numero("v1.10.2") == (1, 10, 2)
    assert tem_nova("1.2.0", "1.1.0") and tem_nova("v1.10.0", "1.9.9")
    assert not tem_nova("1.1.0", "1.1.0") and not tem_nova("1.0.9", "1.1.0")
    assert not tem_nova(None, "1.1.0")


def test_comando_usa_o_instalador_da_versao_publicada():
    cmd = comando_atualizar(Path(r"C:\Users\Zé D'Ávila\Programas\ConvertePedido"), "1.2.0")
    assert cmd[:5] == ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command"]
    assert "$env:CONVERTE_DESTINO = 'C:\\Users\\Zé D''Ávila\\Programas\\ConvertePedido'" in cmd[5]  # aspas escapadas
    assert "$env:CONVERTE_VERSAO = '1.2.0'" in cmd[5]
    assert url_instalador("1.2.0") in cmd[5] and "/releases/download/v1.2.0/instalar.ps1" in url_instalador("1.2.0")
    assert "/main/" not in cmd[5]                     # nunca o que está na branch main
