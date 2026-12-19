"""ConvertePedido — janela principal: menu lateral com as duas etapas, preparar o pedido e colocar os preços."""
import os
import re
import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from tksheet import Sheet

from core import atualizador
from core import config as cfg
from core.colunas_pdf import NOMES_CAMPOS, assinatura
from core.gerador import (MAX_ITENS_POR_MODELO, gerar_tudo, itens_distintos, montar_linhas,
                          nomes_saida, tamanhos_das_partes)
from core.leitor_clientes import buscar_clientes
from core.leitor_pdf import ler_pdfs
from core.leitor_pedido import ErroPlanilha, ler_pedido
from core.leitor_pedido_pdf import (PDFNaoReconhecido, PedidoPDF, codigo_do_cliente, ler_pedido_pdf,
                                    salvar_planilha)
from core.memoria import Memoria
from core.pastas import downloads, guardar_copias, pasta_do_pedido, pasta_pedidos
from core.precificador import OK, SEM_PRODUTO, aplicar_precos
from core.util import apenas_digitos, normalizar_texto, validar_cnpj
from core.versao import VERSAO
from gui.calendario import CampoData
from gui.clientes import BuscaCliente, DialogoCliente
from gui.tema import (AMARELO, BORDA, CORES, EDITAVEL, ESTILO_TABELA, FONTE, FUNDO, LATERAL, LATERAL_ATIVO,
                      LATERAL_TEXTO, LATERAL_TEXTO_2, PRIMARIA, SUCESSO, SUCESSO_HOVER, SUPERFICIE, TEXTO, TEXTO_2, VERMELHO, Aviso,
                      Dialogo, Selo, botao, cartao, rotulo, titulo_campo)

TIPOS_EXCEL = [("Planilha Excel", "*.xlsx *.xlsm")]
TIPOS_PEDIDO = [("Pedido (Excel ou PDF)", "*.xlsx *.xlsm *.pdf"), ("Planilha Excel", "*.xlsx *.xlsm"), ("PDF", "*.pdf")]

# colunas da tabela da etapa 1
C_SIT, C_COD, C_DESC, C_COMPL, C_MARCA, C_QTD, C_FATOR, C_VENDA = range(8)

DICA_PREPARAR = ("Dica: clique duas vezes em Fator ou Qtd venda (colunas azuis) para editar. "
                 "Fator = unidades por embalagem: 1 = unidade, 12 = dúzia, 6 = caixa com 6…")


def abrir_no_windows(caminho: Path) -> None:
    try:
        os.startfile(caminho)  # type: ignore[attr-defined]
    except OSError as e:
        messagebox.showerror("Erro", f"Não consegui abrir:\n{caminho}\n\n{e}")


def para_inteiro(valor) -> int | None:
    try:
        n = float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return int(n) if n.is_integer() and n >= 1 else None


def plural(n: int, singular: str, plural_: str) -> str:
    return f"{n} {singular if n == 1 else plural_}"


def linha_selecionada(tabela: Sheet) -> int:
    sel = tabela.get_currently_selected()
    linha = getattr(sel, "row", None)
    return linha if linha is not None else -1


def ir_para(tabela: Sheet, linha: int, coluna: int, focar: bool = True) -> None:
    tabela.select_cell(linha, coluna)
    tabela.see(linha, coluna)
    if focar:
        tabela.focus_set()


def proxima(linhas: list, condicao, depois_de: int) -> int | None:
    """Índice da próxima linha que atende à condição, voltando ao início no fim da lista."""
    n = len(linhas)
    for k in range(1, n + 1):
        i = (depois_de + k) % n
        if condicao(linhas[i]):
            return i
    return None


class Vazio(ctk.CTkFrame):
    """Tela de "nada aberto ainda", no lugar da tabela."""

    def __init__(self, master, titulo: str, texto: str, acao: tuple[str, object] | None = None):
        super().__init__(master, fg_color=SUPERFICIE, corner_radius=10, border_width=1, border_color=BORDA)
        meio = ctk.CTkFrame(self, fg_color="transparent")
        meio.place(relx=0.5, rely=0.45, anchor="center")
        rotulo(meio, "▤", 44, cor="#c7cdd6").pack()
        rotulo(meio, titulo, 17, "bold").pack(pady=(4, 2))
        rotulo(meio, texto, 13, cor=TEXTO_2, justify="center").pack()
        if acao:
            botao(meio, acao[0], acao[1], "primario", height=42, width=240,
                  font=(FONTE, 14, "bold")).pack(pady=(16, 0))


class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("light")   # o programa foi desenhado claro, mesmo com o Windows no modo escuro
        super().__init__(fg_color=FUNDO)
        self.title(f"ConvertePedido {VERSAO}")
        self.geometry("1280x720")
        self.minsize(1100, 640)
        self.after(0, lambda: self.state("zoomed"))

        self.config_app = cfg.carregar()
        self.memoria = Memoria()
        self.arquivo_clientes = cfg.pasta_programa() / "clientes.txt"   # cliente novo também é gravado nele
        if not self.memoria.clientes() and self.arquivo_clientes.exists():
            self.memoria.importar_clientes(self.arquivo_clientes)  # primeira vez: carrega a lista que vem junto
        self.protocol("WM_DELETE_WINDOW", self._fechar)

        self._montar_lateral()
        conteudo = ctk.CTkFrame(self, fg_color="transparent")
        conteudo.pack(side="left", fill="both", expand=True, padx=20, pady=16)
        self.aba_preparar = AbaPreparar(conteudo, self)
        self.aba_precos = AbaPrecos(conteudo, self)
        self.paginas = {"preparar": self.aba_preparar, "precos": self.aba_precos}
        self.atual = ""
        self.mostrar("preparar")
        self.atualizar_resumo()
        self._procurar_atualizacao()

        for tecla, funcao in [("<Control-o>", self._atalho_abrir), ("<Control-O>", self._atalho_abrir),
                              ("<Control-g>", self._atalho_concluir), ("<Control-G>", self._atalho_concluir),
                              ("<Control-f>", self._atalho_buscar), ("<Control-F>", self._atalho_buscar),
                              ("<F3>", self._atalho_proximo)]:
            self.bind(tecla, funcao)

    # ---- menu lateral ------------------------------------------------
    def _montar_lateral(self):
        lateral = ctk.CTkFrame(self, fg_color=LATERAL, corner_radius=0, width=250)
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)

        rotulo(lateral, "ConvertePedido", 21, "bold", "white", anchor="w").pack(fill="x", padx=22, pady=(24, 0))
        rotulo(lateral, "pedido do cliente → sistema", 12, cor=LATERAL_TEXTO, anchor="w").pack(fill="x", padx=22)

        self._secao(lateral, "Etapas")
        self.nav = {}
        for chave, numero, texto in [("preparar", "1", "Preparar pedido"), ("precos", "2", "Colocar preços")]:
            b = ctk.CTkButton(lateral, text=f"  {numero}    {texto}", anchor="w", height=44, corner_radius=8,
                              font=(FONTE, 14, "bold"), fg_color="transparent", hover_color=LATERAL_ATIVO,
                              text_color=LATERAL_TEXTO, command=lambda c=chave: self.mostrar(c))
            b.pack(fill="x", padx=12, pady=2)
            self.nav[chave] = b

        ctk.CTkButton(lateral, text="  Pasta dos pedidos", anchor="w", height=36, corner_radius=8,
                      font=(FONTE, 13), fg_color="transparent", hover_color=LATERAL_ATIVO, text_color=LATERAL_TEXTO,
                      command=self.abrir_pasta_pedidos).pack(fill="x", padx=12, pady=(8, 1))

        self._secao(lateral, "Cadastros")
        for texto, comando in [("Adicionar cliente…", lambda: self.aba_preparar.novo_cliente()),
                               ("Importar lista de clientes…", lambda: self.aba_preparar.importar_clientes()),
                               ("Aprender de planilha antiga…", lambda: self.aba_preparar.aprender())]:
            ctk.CTkButton(lateral, text=f"  {texto}", anchor="w", height=36, corner_radius=8,
                          font=(FONTE, 13), fg_color="transparent", hover_color=LATERAL_ATIVO,
                          text_color=LATERAL_TEXTO, command=comando).pack(fill="x", padx=12, pady=1)

        rodape = ctk.CTkFrame(lateral, fg_color="transparent")
        rodape.pack(side="bottom", fill="x", padx=22, pady=18)
        self.lbl_memoria = rotulo(rodape, "", 12, cor=LATERAL_TEXTO, anchor="w", justify="left")
        self.lbl_memoria.pack(fill="x")
        self.btn_atualizar = ctk.CTkButton(rodape, text="", height=34, corner_radius=8, font=(FONTE, 12, "bold"),
                                           fg_color=SUCESSO, hover_color=SUCESSO_HOVER, text_color="white",
                                           command=self.atualizar)
        self.lbl_versao = rotulo(rodape, f"Versão {VERSAO}", 11, cor=LATERAL_TEXTO_2, anchor="w")
        self.lbl_versao.pack(fill="x", pady=(6, 0))
        rotulo(rodape, "Ctrl+O abrir · Ctrl+G gerar · F3 próximo", 10, cor=LATERAL_TEXTO_2,
               anchor="w").pack(fill="x")

    @staticmethod
    def _secao(master, texto: str):
        rotulo(master, texto.upper(), 10, "bold", LATERAL_TEXTO_2, anchor="w").pack(
            fill="x", padx=22, pady=(28, 6))

    def mostrar(self, chave: str) -> None:
        if chave == self.atual:
            return
        for c, pagina in self.paginas.items():
            pagina.pack_forget()
            self.nav[c].configure(fg_color="transparent", text_color=LATERAL_TEXTO)
        self.paginas[chave].pack(fill="both", expand=True)
        self.nav[chave].configure(fg_color=LATERAL_ATIVO, text_color="white")
        self.atual = chave

    # ---- atualização pelo GitHub ----------------------------------------
    def _procurar_atualizacao(self) -> None:
        """Pergunta ao GitHub em segundo plano (sem internet, só não mostra nada)."""
        resultado = {}
        threading.Thread(target=lambda: resultado.setdefault("v", atualizador.ultima_versao()), daemon=True).start()

        def conferir(tentativas=40):
            if "v" not in resultado:
                if tentativas:
                    self.after(500, lambda: conferir(tentativas - 1))
                return
            self.versao_nova = resultado["v"] if atualizador.tem_nova(resultado["v"]) else None
            if self.versao_nova:
                self.btn_atualizar.configure(text=f"⬆  Atualizar para {self.versao_nova}")
                self.btn_atualizar.pack(fill="x", pady=(8, 0), before=self.lbl_versao)
            elif resultado["v"]:
                self.lbl_versao.configure(text=f"Versão {VERSAO}  ·  atualizada ✓")

        self.versao_nova = None
        self.after(1500, conferir)

    def atualizar(self) -> None:
        if not atualizador.instalado():
            messagebox.showinfo("Atualizar", "O programa está rodando pelo código (Python). "
                                             "A atualização automática só funciona no programa instalado.")
            return
        if not messagebox.askyesno("Atualizar", f"Instalar a versão {self.versao_nova}?\n\n"
                                                "O programa vai fechar, baixar a versão nova e abrir de novo sozinho. "
                                                "Seus clientes, fatores e pedidos não se perdem."):
            return
        try:
            atualizador.iniciar_atualizacao(cfg.pasta_programa(), self.versao_nova)
        except OSError as e:
            messagebox.showerror("Atualizar", f"Não consegui abrir o atualizador.\n\n{e}")
            return
        self._fechar()

    def abrir_pasta_pedidos(self) -> None:
        pasta = pasta_pedidos(self.config_app)
        pasta.mkdir(parents=True, exist_ok=True)
        abrir_no_windows(pasta)

    def atualizar_resumo(self) -> None:
        self.lbl_memoria.configure(
            text=f"{plural(self.memoria.total_fatores(), 'produto conhecido', 'produtos conhecidos')}\n"
                 f"{plural(len(self.memoria.clientes()), 'cliente cadastrado', 'clientes cadastrados')}")

    # ---- atalhos -----------------------------------------------------
    def _atalho_abrir(self, _e=None):
        self.mostrar("preparar")
        self.aba_preparar.abrir_pedido()
        return "break"

    def _atalho_concluir(self, _e=None):
        if self.atual == "preparar":
            self.aba_preparar.gerar()
        else:
            self.aba_precos.colocar_precos()
        return "break"

    def _atalho_buscar(self, _e=None):
        if self.atual == "preparar":
            self.aba_preparar.focar_busca()
        return "break"

    def _atalho_proximo(self, _e=None):
        if self.atual == "preparar":
            self.aba_preparar.proximo()
        else:
            self.aba_precos.proximo()
        return "break"

    def ocupado(self, sim: bool) -> None:
        self.configure(cursor="watch" if sim else "")
        self.update()

    def _fechar(self):
        self.memoria.fechar()
        self.destroy()


def cabecalho(master, titulo: str, subtitulo: str) -> ctk.CTkFrame:
    topo = ctk.CTkFrame(master, fg_color="transparent")
    topo.pack(fill="x", pady=(0, 12))
    rotulo(topo, titulo, 24, "bold", anchor="w").pack(fill="x")
    rotulo(topo, subtitulo, 13, cor=TEXTO_2, anchor="w").pack(fill="x")
    return topo


class AbaPreparar(ctk.CTkFrame):
    def __init__(self, master, app: App):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.arquivo: Path | None = None
        self.linhas = []
        self.pasta_saida: Path | None = None
        self.originais: list[Path] = []

        cabecalho(self, "Preparar pedido",
                  "Abra o pedido do cliente, confira os fatores de embalagem e gere as planilhas para o sistema.")

        # ---- pedido e cliente ----
        dados = cartao(self)
        dados.pack(fill="x", pady=(0, 12))
        dados.grid_columnconfigure(0, weight=2)
        dados.grid_columnconfigure(1, weight=3)
        px = dict(padx=(16, 0))

        titulo_campo(dados, "Pedido do cliente").grid(row=0, column=0, sticky="w", pady=(12, 2), **px)
        arq = ctk.CTkFrame(dados, fg_color="transparent")
        arq.grid(row=1, column=0, sticky="ew", pady=(0, 14), **px)
        self.lbl_arquivo = rotulo(arq, "Nenhum pedido aberto", 14, "bold", anchor="w")
        self.lbl_arquivo.pack(side="left")
        botao(arq, "Abrir…", self.abrir_pedido, "texto", width=70).pack(side="left", padx=6)

        self.lbl_cliente = titulo_campo(dados, "Cliente")
        self.lbl_cliente.grid(row=0, column=1, sticky="w", pady=(12, 2), **px)
        self.cliente = BuscaCliente(dados, app, ao_mudar=self._cliente_mudou)
        self.cliente.grid(row=1, column=1, sticky="ew", pady=(0, 14), **px)

        titulo_campo(dados, "Data").grid(row=0, column=2, sticky="w", pady=(12, 2), padx=16)
        self.ent_data = CampoData(dados)
        self.ent_data.grid(row=1, column=2, sticky="w", pady=(0, 14), padx=16)

        # ---- contadores, busca ----
        barra = ctk.CTkFrame(self, fg_color="transparent")
        barra.pack(fill="x", pady=(0, 8))
        self.selo_itens = Selo(barra)
        self.selo_novos = Selo(barra, "alerta", lambda: self.proximo("novo"))
        self.selo_ruins = Selo(barra, "erro", lambda: self.proximo("ruim"))
        self.selo_emb = Selo(barra)
        for s in (self.selo_itens, self.selo_novos, self.selo_ruins, self.selo_emb):
            s.pack(side="left", padx=(0, 6))

        botao(barra, "Próximo a conferir  (F3)", lambda: self.proximo(), width=190).pack(side="right")
        self.ent_busca = ctk.CTkEntry(barra, width=280, height=36, font=(FONTE, 13), border_color=BORDA,
                                      placeholder_text="Buscar código ou descrição  (Ctrl+F)")
        self.ent_busca.pack(side="right", padx=8)
        self.ent_busca.bind("<Return>", lambda _e: self.buscar())
        self.ent_busca.bind("<Escape>", lambda _e: self.tabela.focus_set())

        # ---- rodapé (empacotado antes da tabela para ficar sempre visível) ----
        base = ctk.CTkFrame(self, fg_color="transparent")
        base.pack(side="bottom", fill="x", pady=(10, 0))
        self.btn_gerar = botao(base, "Gerar planilhas  (Ctrl+G)", self.gerar, "sucesso", height=44, width=240,
                               font=(FONTE, 14, "bold"))
        self.btn_gerar.pack(side="right")
        self.btn_pasta = botao(base, "Abrir pasta", lambda: abrir_no_windows(self.pasta_saida), height=44,
                               state="disabled")
        self.btn_pasta.pack(side="right", padx=8)
        self.aviso = Aviso(base, DICA_PREPARAR)
        self.aviso.pack(side="left", fill="x", expand=True, padx=(0, 12))

        # ---- tabela / tela vazia ----
        self.area = ctk.CTkFrame(self, fg_color="transparent")
        self.area.pack(fill="both", expand=True)
        self.vazio = Vazio(self.area, "Nenhum pedido aberto",
                           "Abra a planilha (Excel) ou o PDF do pedido que o cliente mandou.",
                           ("Abrir pedido…  (Ctrl+O)", self.abrir_pedido))
        self.tabela = Sheet(
            self.area,
            headers=["Situação", "Código de barras", "Descrição", "Complemento", "Marca",
                     "Qtd cliente (un)", "Fator", "Qtd venda"],
            **ESTILO_TABELA,
        )
        self.tabela.enable_bindings("single_select", "drag_select", "row_select", "column_select",
                                    "arrowkeys", "edit_cell", "copy", "paste", "delete", "undo",
                                    "column_width_resize", "double_click_column_resize", "rc_select")
        self.tabela.readonly_columns([C_SIT, C_COD, C_DESC, C_COMPL, C_MARCA, C_QTD])
        self.tabela.align_columns([C_QTD, C_FATOR, C_VENDA], "center")
        self.tabela.extra_bindings(["end_edit_cell", "end_paste", "end_delete", "end_undo"],
                                   func=lambda _e: self.sincronizar())
        self._mostrar_tabela(False)
        self._atualizar_selos()

    def _mostrar_tabela(self, sim: bool) -> None:
        (self.vazio if sim else self.tabela).pack_forget()
        (self.tabela if sim else self.vazio).pack(fill="both", expand=True)

    # ---- clientes ----------------------------------------------------
    def definir_cliente(self, nome: str, cnpj: str) -> None:
        self.cliente.definir(nome, cnpj)

    def _cliente_mudou(self, _nome: str, cnpj: str) -> None:
        """O CNPJ da loja escolhida aparece pequeno ao lado do título, só para conferir."""
        self.lbl_cliente.configure(text=f"CLIENTE   ·   CNPJ {cnpj}" if cnpj else "CLIENTE")

    def escolher_cliente(self, filtro: str = "") -> None:
        self.cliente.abrir_lista(filtro)

    def novo_cliente(self) -> None:
        """Menu lateral > Adicionar cliente."""
        resultado = DialogoCliente(self, self.app).escolher()
        if not resultado:
            return
        self.app.atualizar_resumo()
        if self.linhas and not self.cliente.cnpj:   # pedido aberto sem cliente: já usa o novo
            self.definir_cliente(*resultado)
        self.aviso.mostrar(f"✓  Cliente \"{resultado[0]}\" salvo no programa e no clientes.txt.", "ok")

    def importar_clientes(self):
        caminho = filedialog.askopenfilename(
            title="Lista de clientes (nome e CNPJ)",
            filetypes=[("Excel, CSV ou texto", "*.xlsx *.xlsm *.xls *.csv *.txt")])
        if not caminho:
            return
        try:
            total, problemas = self.app.memoria.importar_clientes(caminho)
        except (ValueError, OSError) as e:
            messagebox.showerror("Não foi possível ler a lista", str(e))
            return
        self.app.atualizar_resumo()
        msg = f"{total} cliente(s) importado(s). Cadastro com {len(self.app.memoria.clientes())} no total."
        if problemas:
            msg += f"\n\n{len(problemas)} linha(s) ignorada(s):\n" + "\n".join(problemas[:15])
            if len(problemas) > 15:
                msg += f"\n… e mais {len(problemas) - 15}"
            messagebox.showinfo("Importar clientes", msg)
        else:
            self.aviso.mostrar("✓  " + msg, "ok")

    def _identificar_cliente(self, arquivo: Path) -> None:
        """Tenta achar o cliente pelo nome do arquivo; se não der, abre a lista para ele escolher."""
        nome_arquivo = normalizar_texto(arquivo.stem)
        clientes = self.app.memoria.clientes()
        achados = [(n, c) for n, c in clientes if normalizar_texto(n) and normalizar_texto(n) in nome_arquivo]
        if len(achados) == 1:
            self.definir_cliente(*achados[0])
            return
        if achados:  # mesmo cliente com várias lojas: ele escolhe qual
            self.definir_cliente(achados[0][0], "")
            self.after(100, lambda: self.escolher_cliente(achados[0][0]))
            return
        texto = re.sub(r"(?i)^pedido\s*", "", arquivo.stem)
        self.definir_cliente(re.sub(r"\s*\d{1,2}-\d{1,2}(-\d{2,4})?\s*$", "", texto).strip(), "")
        if clientes:
            self.after(100, self.escolher_cliente)

    def _cliente_por_cnpj(self, cnpj: str) -> None:
        """Pedido em PDF traz o CNPJ da loja: acha o cliente direto na lista."""
        for nome, c in self.app.memoria.clientes():
            if apenas_digitos(c) == apenas_digitos(cnpj):
                self.definir_cliente(nome, c)
                return
        self.definir_cliente("", cnpj)
        if messagebox.askyesno("Cliente novo", f"O CNPJ {cnpj} do pedido não está na lista de clientes.\n\n"
                                               "Quer cadastrar esse cliente agora?"):
            resultado = DialogoCliente(self, self.app, cnpj=cnpj).escolher()
            if resultado:
                self.definir_cliente(*resultado)
                self.app.atualizar_resumo()

    # ---- ações -------------------------------------------------------
    def abrir_pedido(self):
        caminho = filedialog.askopenfilename(title="Pedido do cliente (planilha ou PDF)", filetypes=TIPOS_PEDIDO,
                                             initialdir=downloads())
        if not caminho:
            return
        pedido_pdf = None
        originais = [Path(caminho)]
        self.app.ocupado(True)
        try:
            if Path(caminho).suffix.lower() == ".pdf":
                # o PDF vira uma planilha ao lado dele; a etapa 2 coloca os preços nessa planilha
                pedido_pdf = self._ler_pdf(caminho)
                if pedido_pdf is None:
                    return
                caminho = salvar_planilha(pedido_pdf, Path(caminho).with_suffix(".xlsx"))
                originais.append(Path(caminho))
            itens = ler_pedido(caminho)
        except PermissionError as e:
            messagebox.showerror("Erro", f"Feche o arquivo no Excel e tente de novo.\n\n{e}")
            return
        except (ErroPlanilha, OSError) as e:
            messagebox.showerror("Não foi possível ler o pedido", str(e))
            return
        finally:
            self.app.ocupado(False)

        self.arquivo = Path(caminho)
        self.originais = originais   # o que o cliente mandou: vai copiado para a pasta do pedido
        fatores = self.app.memoria.obter_fatores(i.codigo for i in itens)
        self.linhas = montar_linhas(itens, fatores)
        self.lbl_arquivo.configure(text=self.arquivo.name)
        self.btn_pasta.configure(state="disabled")
        self.pasta_saida = None
        self.aviso.limpar()
        self.preencher_tabela()
        self.app.aba_precos.definir_original(self.arquivo)
        cliente = codigo_do_cliente(pedido_pdf, self.app.memoria.clientes()) if pedido_pdf else None
        if pedido_pdf and pedido_pdf.cnpj:
            self._cliente_por_cnpj(pedido_pdf.cnpj)
        elif cliente:   # PDF sem CNPJ, mas com o código do cliente
            self.definir_cliente(*cliente)
        else:
            self._identificar_cliente(self.arquivo)

    def _ler_pdf(self, caminho) -> PedidoPDF | None:
        """Lê o pedido em PDF. Modelo que o programa não entende (ou leitura que não bate com o total)
        abre a tela de mapear colunas; o mapeamento fica salvo para os próximos PDFs desse modelo."""
        memoria = self.app.memoria
        pedido = None
        try:
            pedido = ler_pedido_pdf(caminho, memoria.perfis_pdf())
        except PDFNaoReconhecido as e:
            if not e.colunas:
                raise
            colunas, motivo = e.colunas, str(e)
        else:
            if not pedido.avisos:
                return pedido
            self.app.ocupado(False)
            if not messagebox.askyesno("Confira o pedido", "\n\n".join(pedido.avisos) +
                                       "\n\nQuer conferir as colunas que o programa leu do PDF?"):
                return pedido
            colunas, motivo = pedido.colunas, "\n\n".join(pedido.avisos)

        self.app.ocupado(False)
        escolha = DialogoColunas(self, caminho, colunas, motivo, memoria.perfis_pdf()).escolher()
        if escolha is None:
            return pedido   # cancelou: segue com o que já tinha lido (ou nada)
        memoria.salvar_perfil_pdf(*escolha)
        pedido = ler_pedido_pdf(caminho, memoria.perfis_pdf())
        if pedido.avisos:
            messagebox.showwarning("Confira o pedido", "\n\n".join(pedido.avisos))
        return pedido

    @staticmethod
    def _situacao(l) -> str:
        partes = (["Novo"] if not l.conhecido else []) + (["Não fecha"] if not l.exato else [])
        return " · ".join(partes) or "✓ OK"

    @staticmethod
    def _pendente(l) -> bool:
        return not l.conhecido or not l.exato

    def preencher_tabela(self):
        dados = [[self._situacao(l), l.item.codigo, l.item.descricao, l.item.complemento, l.item.marca,
                  l.item.quantidade, l.fator, l.qtd_venda] for l in self.linhas]
        self.tabela.set_sheet_data(dados, reset_highlights=True)
        self.tabela.set_all_cell_sizes_to_text()
        self._mostrar_tabela(bool(self.linhas))
        self.colorir()

    def colorir(self):
        self.tabela.dehighlight_all(redraw=False)
        self.tabela.highlight_columns([C_FATOR, C_VENDA], bg=EDITAVEL, redraw=False)
        novos = [i for i, l in enumerate(self.linhas) if not l.conhecido]
        if novos:
            self.tabela.highlight_rows(novos, bg=AMARELO, redraw=False)
        for i, l in enumerate(self.linhas):
            if not l.exato:
                self.tabela.highlight_cells(i, C_VENDA, bg=VERMELHO, redraw=False)
                self.tabela.highlight_cells(i, C_SIT, bg=VERMELHO, redraw=False)
        self.tabela.redraw()
        self._atualizar_selos()

    def _atualizar_selos(self):
        novos = sum(1 for l in self.linhas if not l.conhecido)
        ruins = sum(1 for l in self.linhas if not l.exato)
        self.selo_itens.configure(text=plural(len(self.linhas), "item", "itens"))
        self.selo_novos.configure(text=plural(novos, "novo", "novos") + ("  ›" if novos else ""))
        self.selo_ruins.configure(text=f"{ruins} não fecha{'m' if ruins != 1 else ''}" + ("  ›" if ruins else ""))
        self.selo_emb.configure(text=plural(sum(l.qtd_venda for l in self.linhas), "embalagem", "embalagens"))
        self.selo_novos.configure(fg_color=CORES["alerta" if novos else "neutro"][0])
        self.selo_ruins.configure(fg_color=CORES["erro" if ruins else "neutro"][0])

    def sincronizar(self):
        """Lê o que ele editou na tabela e recalcula."""
        for i, l in enumerate(self.linhas):
            fator = para_inteiro(self.tabela.get_cell_data(i, C_FATOR))
            venda = para_inteiro(self.tabela.get_cell_data(i, C_VENDA))
            if fator is None:
                fator = l.fator
            if fator != l.fator:
                l.fator = fator
                l.conhecido = True
                l.recalcular()
            elif venda is not None and venda != l.qtd_venda:
                l.qtd_venda = venda
                l.qtd_manual = True
            self.tabela.set_cell_data(i, C_FATOR, l.fator, redraw=False)
            self.tabela.set_cell_data(i, C_VENDA, l.qtd_venda, redraw=False)
            self.tabela.set_cell_data(i, C_SIT, self._situacao(l), redraw=False)
        self.colorir()

    # ---- navegação ---------------------------------------------------
    def proximo(self, tipo: str = "pendente") -> None:
        """Vai para a próxima linha amarela/vermelha, já na coluna Fator para digitar."""
        if not self.linhas:
            return
        condicao = {"pendente": self._pendente,
                    "novo": lambda l: not l.conhecido,
                    "ruim": lambda l: not l.exato}[tipo]
        i = proxima(self.linhas, condicao, linha_selecionada(self.tabela))
        if i is None:
            self.aviso.mostrar("✓  Nada para conferir: todos os itens estão OK.", "ok")
            return
        ir_para(self.tabela, i, C_VENDA if tipo == "ruim" else C_FATOR)

    def focar_busca(self) -> None:
        self.ent_busca.focus_set()
        self.ent_busca.select_range(0, "end")

    def buscar(self) -> None:
        termo = normalizar_texto(self.ent_busca.get())
        if not termo or not self.linhas:
            return
        i = proxima(self.linhas, lambda l: termo in normalizar_texto(
            f"{l.item.codigo} {l.item.descricao} {l.item.complemento} {l.item.marca}"),
            linha_selecionada(self.tabela))
        if i is None:
            self.aviso.mostrar(f"Nada encontrado para \"{self.ent_busca.get()}\".", "alerta")
            return
        self.aviso.limpar()
        ir_para(self.tabela, i, C_DESC, focar=False)   # foco fica na busca: Enter de novo acha o próximo

    def gerar(self):
        if not self.linhas:
            messagebox.showwarning("Atenção", "Abra primeiro o pedido do cliente.")
            return
        cliente = self.cliente.get()
        cnpj = self.cliente.cnpj
        data = self.ent_data.get()
        if not cliente:
            messagebox.showwarning("Atenção", "Escolha o cliente: digite o código, o nome ou o CNPJ.")
            self.cliente.focar()
            return
        if not cnpj:
            achados = buscar_clientes(self.app.memoria.clientes(), cliente)
            if len(achados) == 1:   # o que ele digitou só bate com uma loja: usa ela
                self.definir_cliente(*achados[0])
                cliente, cnpj = achados[0]
        if not data:
            messagebox.showwarning("Atenção", "Data inválida. Clique no calendário e escolha o dia.")
            self.ent_data.abrir()
            return
        if not validar_cnpj(cnpj) and not messagebox.askyesno(
                "Cliente sem CNPJ", f"Nenhuma loja da lista foi escolhida para \"{cliente}\", então as planilhas "
                                    "vão sem CNPJ.\n\nGerar mesmo assim?"):
            self.cliente.focar()
            return
        ruins = sum(1 for l in self.linhas if not l.exato)
        if ruins and not messagebox.askyesno(
                "Conferir", f"{ruins} item(ns) com quantidade que não fecha a embalagem "
                            "(em vermelho). Gerar mesmo assim?"):
            return

        max_itens = DialogoDivisao(self, itens_distintos(self.linhas),
                                   self.app.config_app["max_itens_por_modelo"]).escolher()
        if max_itens is None:
            return

        pasta = pasta_do_pedido(pasta_pedidos(self.app.config_app), cliente, self.ent_data.data, self.arquivo)
        nome_editada, _ = nomes_saida(cliente, data)
        if (pasta / nome_editada).exists() and not messagebox.askyesno(
                "Substituir?", f"Já existem planilhas geradas em:\n{pasta}\n\nSubstituir?"):
            return

        self.app.ocupado(True)
        try:
            for antigo in pasta.glob("Planilha Modelo ION *.xls") if pasta.exists() else []:
                antigo.unlink()
            copias = guardar_copias(self.originais or [self.arquivo], pasta)
            _, modelos = gerar_tudo(
                self.linhas, cliente, cnpj, pasta, data,
                tamanho_fonte=self.app.config_app["tamanho_fonte_editada"],
                max_itens=max_itens)
            self.app.memoria.salvar_fatores(
                (l.item.codigo, l.fator, l.item.descricao) for l in self.linhas)
            if validar_cnpj(cnpj):
                self.app.memoria.salvar_cliente(cliente, cnpj)
        except PermissionError as e:
            messagebox.showerror("Erro", f"Feche o arquivo no Excel e tente de novo.\n\n{e}")
            return
        except OSError as e:
            messagebox.showerror("Erro", str(e))
            return
        finally:
            self.app.ocupado(False)

        for l in self.linhas:
            l.conhecido = True
        self.sincronizar()
        self.app.atualizar_resumo()
        self.pasta_saida = pasta
        self.btn_pasta.configure(state="normal")
        planilha = next((c for c in copias if c.suffix.lower() in (".xlsx", ".xlsm")), None)
        if planilha:   # etapa 2 já usa a cópia organizada e salva a planilha com preço na mesma pasta
            self.app.aba_precos.definir_original(planilha)
        self.aviso.mostrar(f"✓  Planilhas geradas: a editada e {plural(len(modelos), 'modelo', 'modelos')}, "
                           f"em \"{pasta.parent.name}\\{pasta.name}\".", "ok")

    def aprender(self):
        caminhos = filedialog.askopenfilenames(title="Planilhas já editadas à mão", filetypes=TIPOS_EXCEL)
        if not caminhos:
            return
        total, erros = 0, []
        self.app.ocupado(True)
        try:
            for c in caminhos:
                try:
                    total += self.app.memoria.aprender_de_editada(c)
                except (ValueError, ErroPlanilha, OSError) as e:
                    erros.append(f"{Path(c).name}: {e}")
        finally:
            self.app.ocupado(False)
        self.app.atualizar_resumo()
        msg = f"{total} fator(es) aprendido(s). Memória com {self.app.memoria.total_fatores()} produtos."
        if erros:
            messagebox.showinfo("Aprender", msg + "\n\nNão consegui ler:\n" + "\n".join(erros))
        else:
            self.aviso.mostrar("✓  " + msg, "ok")
        if self.linhas:
            fatores = self.app.memoria.obter_fatores(l.item.codigo for l in self.linhas)
            for l in self.linhas:
                if l.item.codigo in fatores:
                    l.fator, l.conhecido = fatores[l.item.codigo], True
                    l.recalcular()
            self.preencher_tabela()


class DialogoDivisao(Dialogo):
    """Pergunta em quantos itens dividir cada planilha modelo, mostrando como vai ficar."""

    def __init__(self, master, total: int, padrao: int):
        super().__init__(master, "Dividir planilhas", 480, 270)
        self.total = total
        self.resultado: int | None = None

        rotulo(self, f"O pedido tem {total} itens.", 16, "bold", anchor="w").pack(fill="x", padx=20, pady=(20, 0))
        rotulo(self, "Em quantos itens dividir cada planilha modelo?", 13, cor=TEXTO_2,
               anchor="w").pack(fill="x", padx=20, pady=(0, 10))
        self.entrada = ctk.CTkEntry(self, width=110, height=40, font=(FONTE, 18), justify="center",
                                    border_color=BORDA)
        self.entrada.insert(0, str(padrao))
        self.entrada.pack(anchor="w", padx=20)
        self.entrada.bind("<KeyRelease>", lambda _e: self._atualizar())
        self.entrada.bind("<Return>", lambda _e: self._confirmar())
        self.lbl_previa = rotulo(self, "", 13, anchor="w", justify="left", wraplength=440)
        self.lbl_previa.pack(fill="x", padx=20, pady=10)
        self.rodape("Gerar planilhas", self._confirmar)

        self._atualizar()
        self.after(150, self._focar)

    def _focar(self):
        self.grab_set()
        self.entrada.focus_set()
        self.entrada.select_range(0, "end")

    def _valor(self) -> int | None:
        return para_inteiro(self.entrada.get())

    def _atualizar(self):
        valor = self._valor()
        if valor is None:
            self.lbl_previa.configure(text="Digite um número inteiro maior que zero.", text_color=CORES["erro"][1])
            return
        partes = tamanhos_das_partes(self.total, valor)
        divisao = " + ".join(map(str, partes)) if len(partes) <= 8 else f"{partes[0]} cada, a última com {partes[-1]}"
        aviso = (f"\nO sistema costuma aceitar no máximo {MAX_ITENS_POR_MODELO} itens por planilha."
                 if valor > MAX_ITENS_POR_MODELO else "")
        self.lbl_previa.configure(text=f"Vai gerar {plural(len(partes), 'planilha', 'planilhas')}: {divisao}{aviso}",
                                  text_color=CORES["erro"][1] if aviso else TEXTO)

    def _confirmar(self):
        valor = self._valor()
        if valor is None:
            return
        if valor > MAX_ITENS_POR_MODELO and not messagebox.askyesno(
                "Limite do sistema", f"O sistema costuma aceitar no máximo {MAX_ITENS_POR_MODELO} itens por "
                                     f"planilha e você pediu {valor}. Gerar mesmo assim?", parent=self):
            return
        self.resultado = valor
        self.destroy()

    def escolher(self) -> int | None:
        self.wait_window()
        return self.resultado


class DialogoColunas(Dialogo):
    """Mapear colunas de um modelo de PDF novo: diz o que é cada coluna e vê os itens lidos na hora."""

    def __init__(self, master, caminho, colunas, motivo: str, perfis: dict[str, list]):
        super().__init__(master, "Colunas do PDF", 1100, 680, redimensionar=True)
        self.caminho = caminho
        self.perfis = perfis
        self.assinatura = assinatura(colunas)
        self.resultado: tuple[str, list] | None = None
        self.campo_por_nome = {nome: campo for campo, nome in NOMES_CAMPOS.items()}

        alerta = Aviso(self)
        alerta.pack(fill="x", padx=20, pady=(18, 6))
        alerta.lbl.configure(wraplength=1020)
        alerta.mostrar(motivo, "erro")
        rotulo(self, "Escolha o que é cada coluna do PDF. O programa guarda e, nos próximos pedidos desse modelo, "
                     "lê sozinho.\nO mínimo é: código de barras, descrição e uma quantidade.",
               13, cor=TEXTO_2, justify="left", anchor="w").pack(fill="x", padx=20, pady=(0, 10))

        grade = ctk.CTkScrollableFrame(self, height=80, orientation="horizontal", fg_color=FUNDO)
        grade.pack(fill="x", padx=20)
        self.menus = []
        for i, c in enumerate(colunas):
            rotulo(grade, c.titulo, 13, "bold").grid(row=0, column=i, padx=6, pady=(6, 2))
            menu = ctk.CTkOptionMenu(grade, values=list(NOMES_CAMPOS.values()), width=170, font=(FONTE, 12),
                                     fg_color=SUPERFICIE, button_color=PRIMARIA, text_color=TEXTO,
                                     command=lambda _v: self._atualizar())
            menu.set(NOMES_CAMPOS[c.campo])
            menu.grid(row=1, column=i, padx=6, pady=(0, 8))
            self.menus.append(menu)

        self.lbl_previa = rotulo(self, "", 13, anchor="w", justify="left", wraplength=1050)
        self.lbl_previa.pack(fill="x", padx=20, pady=(10, 6))
        self.btn_ok = self.rodape("Usar estas colunas", self._confirmar)

        self.previa = Sheet(self, headers=["Código de barras", "Descrição", "Marca", "Qtd cliente (un)"],
                            **ESTILO_TABELA)
        self.previa.pack(fill="both", expand=True, padx=20)

        self._atualizar()
        self.after(150, self.grab_set)

    def _campos(self) -> list:
        return [self.campo_por_nome[m.get()] for m in self.menus]

    def _atualizar(self):
        self.configure(cursor="watch")
        self.update()
        try:
            pedido = ler_pedido_pdf(self.caminho, {**self.perfis, self.assinatura: self._campos()})
        except ErroPlanilha as e:
            self.previa.set_sheet_data([])
            self.lbl_previa.configure(text=str(e), text_color=CORES["erro"][1])
            self.btn_ok.configure(state="disabled")
            return
        finally:
            self.configure(cursor="")
        self.previa.set_sheet_data([[i.codigo, i.descricao, i.marca, i.quantidade] for i in pedido.itens])
        self.previa.set_all_column_widths()
        texto = f"{len(pedido.itens)} itens lidos, {sum(i.quantidade for i in pedido.itens):g} unidades."
        if pedido.avisos:
            texto += "\n" + "\n".join(pedido.avisos)
        self.lbl_previa.configure(text=texto, text_color=CORES["erro"][1] if pedido.avisos else TEXTO)
        self.btn_ok.configure(state="normal")

    def _confirmar(self):
        self.resultado = (self.assinatura, self._campos())
        self.destroy()

    def escolher(self) -> tuple[str, list] | None:
        self.wait_window()
        return self.resultado


def situacao_preco(l) -> str:
    if l.status == SEM_PRODUTO:
        return "Sem produto"
    if l.status != OK:
        return l.status
    return "Conferir" if l.observacao else "✓ OK"


class AbaPrecos(ctk.CTkFrame):
    def __init__(self, master, app: App):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.original: Path | None = None
        self.pdfs: list[Path] = []
        self.resultado: Path | None = None
        self.linhas = []

        cabecalho(self, "Colocar preços",
                  "Junte a planilha original do cliente com o(s) PDF(s) que o sistema devolveu.")

        # ---- passos: planilha, PDFs, colocar preços ----
        passos = cartao(self)
        passos.pack(fill="x", pady=(0, 12))
        passos.grid_columnconfigure((0, 1), weight=1, uniform="passo")

        self.lbl_original = self._passo(passos, 0, "1 · Planilha original do cliente", "Nenhuma escolhida",
                                        self.escolher_original)
        self.lbl_pdfs = self._passo(passos, 1, "2 · PDF(s) devolvidos pelo sistema", "Nenhum escolhido",
                                    self.escolher_pdfs)
        botao(passos, "Colocar preços  (Ctrl+G)", self.colocar_precos, "sucesso", height=48, width=240,
              font=(FONTE, 14, "bold")).grid(row=0, column=2, rowspan=2, padx=16, pady=14, sticky="e")

        # ---- contadores ----
        barra = ctk.CTkFrame(self, fg_color="transparent")
        barra.pack(fill="x", pady=(0, 8))
        self.selo_ok = Selo(barra, "ok")
        self.selo_sem = Selo(barra, "erro", lambda: self.proximo(lambda l: l.status != OK))
        self.selo_conf = Selo(barra, "alerta", lambda: self.proximo(lambda l: bool(l.observacao)))
        for s in (self.selo_ok, self.selo_sem, self.selo_conf):
            s.pack(side="left", padx=(0, 6))
        botao(barra, "Próximo a conferir  (F3)", lambda: self.proximo(), width=190).pack(side="right")

        self.alertas = Aviso(self)
        self.alertas.lbl.configure(wraplength=1100)

        # ---- rodapé ----
        base = ctk.CTkFrame(self, fg_color="transparent")
        base.pack(side="bottom", fill="x", pady=(10, 0))
        self.btn_abrir = botao(base, "Abrir planilha com preço", lambda: abrir_no_windows(self.resultado),
                               "primario", height=44, width=240, state="disabled", font=(FONTE, 14, "bold"))
        self.btn_abrir.pack(side="right")
        self.aviso = Aviso(base, "Vermelho = sem produto no PDF (fica sem preço).  "
                                 "Amarelo = confira a quantidade ou a embalagem.")
        self.aviso.pack(side="left", fill="x", expand=True, padx=(0, 12))

        # ---- tabela / tela vazia ----
        self.area = ctk.CTkFrame(self, fg_color="transparent")
        self.area.pack(fill="both", expand=True)
        self.vazio = Vazio(self.area, "Nada processado ainda",
                           "Escolha a planilha original e os PDFs acima e clique em \"Colocar preços\".\n"
                           "Se você usou a etapa 1, a planilha já vem escolhida.")
        self.vazio.pack(fill="both", expand=True)
        self.tabela = Sheet(
            self.area,
            headers=["Situação", "Código de barras", "Descrição", "Complemento", "Qtd cliente", "Fator",
                     "Qtd PDF", "Preço PDF", "Preço unitário", "Conferir"],
            **ESTILO_TABELA,
        )
        self.tabela.enable_bindings("single_select", "drag_select", "row_select", "arrowkeys", "copy",
                                    "column_width_resize", "double_click_column_resize", "rc_select")
        self.tabela.align_columns([4, 5, 6, 7, 8], "center")
        self._atualizar_selos(None)

    def _passo(self, master, coluna: int, titulo: str, vazio: str, comando) -> ctk.CTkLabel:
        titulo_campo(master, titulo).grid(row=0, column=coluna, sticky="w", padx=16, pady=(14, 2))
        linha = ctk.CTkFrame(master, fg_color="transparent")
        linha.grid(row=1, column=coluna, sticky="ew", padx=16, pady=(0, 14))
        lbl = rotulo(linha, vazio, 14, "bold", TEXTO_2, anchor="w")
        lbl.pack(side="left")
        botao(linha, "Escolher…", comando, "texto", width=90).pack(side="left", padx=6)
        return lbl

    def definir_original(self, caminho: Path):
        self.original = Path(caminho)
        self.lbl_original.configure(text=self.original.name, text_color=TEXTO)

    def escolher_original(self):
        base = pasta_pedidos(self.app.config_app)
        caminho = filedialog.askopenfilename(title="Planilha ORIGINAL do pedido do cliente", filetypes=TIPOS_EXCEL,
                                             initialdir=self.original.parent if self.original else
                                             (base if base.exists() else downloads()))
        if caminho:
            self.definir_original(caminho)

    def escolher_pdfs(self):
        caminhos = filedialog.askopenfilenames(title="PDF(s) de pedido do sistema",
                                               filetypes=[("PDF", "*.pdf")], initialdir=downloads())
        if caminhos:
            self.pdfs = [Path(c) for c in caminhos]
            texto = self.pdfs[0].name if len(self.pdfs) == 1 else f"{len(self.pdfs)} PDFs escolhidos"
            self.lbl_pdfs.configure(text=texto, text_color=TEXTO)

    def _atualizar_selos(self, rel) -> None:
        com, sem, conf = (rel.com_preco, rel.sem_produto, rel.para_conferir) if rel else (0, 0, 0)
        self.selo_ok.configure(text=f"{com} com preço")
        self.selo_sem.configure(text=f"{sem} sem produto" + ("  ›" if sem else ""),
                                fg_color=CORES["erro" if sem else "neutro"][0])
        self.selo_conf.configure(text=f"{conf} para conferir" + ("  ›" if conf else ""),
                                 fg_color=CORES["alerta" if conf else "neutro"][0])

    def proximo(self, condicao=None) -> None:
        if not self.linhas:
            return
        i = proxima(self.linhas, condicao or (lambda l: l.status != OK or bool(l.observacao)),
                    linha_selecionada(self.tabela))
        if i is None:
            self.aviso.mostrar("✓  Nada para conferir.", "ok")
            return
        ir_para(self.tabela, i, 2)

    def colocar_precos(self):
        if not self.original or not self.pdfs:
            messagebox.showwarning("Atenção", "Escolha a planilha original do cliente e o(s) PDF(s).")
            return
        destino = filedialog.asksaveasfilename(
            title="Salvar planilha com preço", defaultextension=".xlsx", filetypes=TIPOS_EXCEL,
            initialdir=self.original.parent, initialfile=f"{self.original.stem} COM PRECO.xlsx")
        if not destino:
            return
        if Path(destino).resolve() == self.original.resolve():
            messagebox.showwarning("Atenção", "Salve com outro nome para não perder o arquivo original.")
            return

        self.app.ocupado(True)
        try:
            pdf = ler_pdfs(self.pdfs)
            rel = aplicar_precos(self.original, pdf, self.app.memoria.obter_fatores, Path(destino),
                                 self.app.config_app["casas_decimais_preco"])
        except PermissionError as e:
            messagebox.showerror("Erro", f"Feche o arquivo no Excel e tente de novo.\n\n{e}")
            return
        except Exception as e:  # PDF corrompido, planilha errada etc.
            messagebox.showerror("Erro", str(e))
            return
        finally:
            self.app.ocupado(False)

        avisos = list(rel.avisos)
        if rel.sem_fator:
            avisos.append(f"{rel.sem_fator} produto(s) sem fator na memória — considerei unidade (fator 1). "
                          "Gere as planilhas na etapa 1 antes para gravar os fatores.")
        if avisos:
            self.alertas.mostrar("⚠  " + "\n⚠  ".join(avisos), "erro")
            self.alertas.pack(fill="x", pady=(0, 8), before=self.area)
        else:
            self.alertas.pack_forget()
        self._atualizar_selos(rel)

        moeda = lambda v: "" if v is None else f"{v:.2f}".replace(".", ",")
        self.linhas = rel.linhas
        dados = [[situacao_preco(l), l.codigo, l.descricao, l.complemento, l.qtd_cliente, l.fator,
                  "" if l.qtd_pdf is None else f"{l.qtd_pdf:g}", moeda(l.preco_pdf),
                  moeda(l.preco_unitario), l.observacao] for l in rel.linhas]
        self.tabela.set_sheet_data(dados, reset_highlights=True)
        self.tabela.dehighlight_all(redraw=False)
        self.tabela.highlight_rows([i for i, l in enumerate(rel.linhas) if l.status != OK],
                                   bg=VERMELHO, redraw=False)
        self.tabela.highlight_rows([i for i, l in enumerate(rel.linhas) if l.observacao],
                                   bg=AMARELO, redraw=False)
        self.tabela.set_all_cell_sizes_to_text()
        self.vazio.pack_forget()
        self.tabela.pack(fill="both", expand=True)
        self.resultado = rel.arquivo
        self.btn_abrir.configure(state="normal")
        try:   # os PDFs que o sistema devolveu ficam junto com a planilha com preço
            guardar_copias(self.pdfs, rel.arquivo.parent)
        except OSError:
            pass
        self.aviso.mostrar(f"✓  Salvo: {rel.arquivo.name}", "ok")


def main():
    App().mainloop()
