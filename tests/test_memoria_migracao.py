"""Ao trocar o nome do programa, a memória (fatores e clientes) vem junto."""
from core import memoria


def test_traz_a_memoria_do_nome_antigo(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    antiga = tmp_path / "DeParaPedidos" / "memoria.db"
    antiga.parent.mkdir()
    m = memoria.Memoria(antiga)
    m.salvar_fatores([("7891000000001", 12, "Produto")])
    m.fechar()

    caminho = memoria.caminho_padrao()
    assert caminho == tmp_path / "ConvertePedido" / "memoria.db"
    m = memoria.Memoria(caminho)
    assert m.obter_fatores(["7891000000001"]) == {"7891000000001": 12}
    m.fechar()
    assert antiga.exists()                                   # a antiga fica de reserva


def test_instalacao_nova_comeca_vazia(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    caminho = memoria.caminho_padrao()
    assert caminho.parent.name == "ConvertePedido" and not caminho.exists()
