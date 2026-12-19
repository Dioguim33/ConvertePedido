"""Clientes: campo único de busca (código, nome ou CNPJ), lista completa e cadastro."""
from tkinter import messagebox, ttk

import customtkinter as ctk

from core.leitor_clientes import (buscar_clientes, codigo_valido, formatar_codigo, juntar_codigo, salvar_no_txt,
                                  separar_codigo)
from core.util import apenas_digitos, formatar_cnpj, validar_cnpj
from gui.tema import (BORDA, CORES, FONTE, PRIMARIA, SUPERFICIE, TEXTO, TEXTO_2, Dialogo, botao, rotulo,
                      titulo_campo)

COLUNAS = [("nome", "Nome", 380, "w", True), ("codigo", "Código", 110, "center", False),
           ("cnpj", "CNPJ", 190, "center", False)]
ALTURA_LINHA = 34


def tabela_clientes(master, linhas_visiveis: int = 10) -> ttk.Treeview:
    """Tabela Nome | Código | CNPJ no visual do programa."""
    estilo = ttk.Style(master)
    estilo.configure("Clientes.Treeview", font=(FONTE, 12), rowheight=ALTURA_LINHA, background=SUPERFICIE,
                     fieldbackground=SUPERFICIE, foreground=TEXTO, borderwidth=0)
    estilo.configure("Clientes.Treeview.Heading", font=(FONTE, 11, "bold"), foreground=TEXTO_2, padding=(8, 6))
    estilo.map("Clientes.Treeview", background=[("selected", PRIMARIA)], foreground=[("selected", "white")])
    estilo.layout("Clientes.Treeview", [("Clientes.Treeview.treearea", {"sticky": "nswe"})])
    arvore = ttk.Treeview(master, columns=[c[0] for c in COLUNAS], show="headings", selectmode="browse",
                          style="Clientes.Treeview", height=linhas_visiveis)
    for coluna, titulo, largura, ancora, esticar in COLUNAS:
        arvore.heading(coluna, text=titulo, anchor=ancora)
        arvore.column(coluna, width=largura, minwidth=80, anchor=ancora, stretch=esticar)
    arvore.tag_configure("par", background="#f8fafc")
    return arvore


def preencher(arvore: ttk.Treeview, clientes: list[tuple[str, str]]) -> None:
    arvore.delete(*arvore.get_children())
    for i, (n, c) in enumerate(clientes):
        nome, codigo = separar_codigo(n)
        arvore.insert("", "end", iid=str(i), values=(nome, codigo, c), tags=("par",) if i % 2 else ())


def selecionar(arvore: ttk.Treeview, i: int) -> None:
    arvore.selection_set(str(i))
    arvore.focus(str(i))
    arvore.see(str(i))


def selecionado(arvore: ttk.Treeview) -> int | None:
    sel = arvore.selection()
    return int(sel[0]) if sel else None


def dados_da_busca(termo: str) -> dict:
    """O que ele digitou na busca vai para o campo certo do cadastro."""
    termo = termo.strip()
    if validar_cnpj(termo):
        return {"cnpj": termo}
    if termo and codigo_valido(termo):
        return {"codigo": termo}
    return {"nome": termo} if termo else {}


class BuscaCliente(ctk.CTkFrame):
    """Campo do cliente: digita código, nome ou CNPJ e escolhe na lista que abre embaixo.
    O botão "Escolher…" abre a lista completa. O CNPJ da loja escolhida fica em self.cnpj."""

    MAX_LINHAS = 8

    def __init__(self, master, app, ao_mudar=None):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.ao_mudar = ao_mudar
        self.cnpj = ""
        self.nome_escolhido = ""
        self.resultados: list[tuple[str, str]] = []

        self.entrada = ctk.CTkEntry(self, height=36, font=(FONTE, 13), border_color=BORDA,
                                    placeholder_text="Digite o código, o nome ou o CNPJ do cliente…")
        self.entrada.pack(side="left", fill="x", expand=True)
        self.btn_escolher = botao(self, "Escolher…", self.abrir_lista, width=96)
        self.btn_escolher.pack(side="left", padx=(6, 0))

        topo = self.winfo_toplevel()
        self.caixa = ctk.CTkFrame(topo, fg_color=SUPERFICIE, border_width=1, border_color=BORDA, corner_radius=8)
        self.caixa.pack_propagate(False)   # tamanho calculado em mostrar()
        self.arvore = tabela_clientes(self.caixa, self.MAX_LINHAS)
        self.arvore.pack(fill="x", padx=4, pady=(4, 0))
        rodape = ctk.CTkFrame(self.caixa, fg_color="transparent")
        rodape.pack(fill="x", padx=10, pady=(2, 6))
        self.lbl_info = rotulo(rodape, "", 12, cor=TEXTO_2, anchor="w")
        self.lbl_info.pack(side="left")
        botao(rodape, "+  Novo cliente", self._cadastrar, "texto", height=28).pack(side="right")

        e = self.entrada._entry   # add="+": o CTkEntry usa FocusIn/FocusOut para o texto de exemplo
        e.bind("<KeyRelease>", self._tecla, add="+")
        e.bind("<Down>", lambda _e: self._mover(1), add="+")
        e.bind("<Up>", lambda _e: self._mover(-1), add="+")
        e.bind("<Return>", lambda _e: self._enter(), add="+")
        e.bind("<Escape>", lambda _e: self.fechar(), add="+")
        e.bind("<Button-1>", lambda _e: self.after(10, self.mostrar), add="+")
        e.bind("<FocusIn>", lambda _e: self.after(1, lambda: e.select_range(0, "end")), add="+")
        e.bind("<FocusOut>", lambda _e: self.after(150, self._talvez_fechar), add="+")
        self.arvore.bind("<ButtonRelease-1>", self._clique_lista)
        topo.bind("<Button-1>", self._clique_fora, add="+")
        topo.bind("<Configure>", lambda ev: self.fechar() if ev.widget is topo else None, add="+")

    # ---- valor -------------------------------------------------------
    def get(self) -> str:
        return self.entrada.get().strip()

    def definir(self, nome: str, cnpj: str) -> None:
        self.entrada.delete(0, "end")
        if nome:
            self.entrada.insert(0, nome)
        self.cnpj = cnpj
        self.nome_escolhido = nome
        self.fechar()
        if self.ao_mudar:
            self.ao_mudar(nome, cnpj)

    def focar(self) -> None:
        self.entrada.focus_set()
        self.mostrar()

    # ---- lista embaixo do campo ---------------------------------------
    def _tecla(self, evento):
        if evento.keysym in ("Up", "Down", "Return", "Escape", "Tab", "Shift_L", "Shift_R", "Control_L"):
            return
        if self.nome_escolhido and self.get() != self.nome_escolhido:   # mudou o texto: a loja escolhida sai
            self.cnpj = ""
            self.nome_escolhido = ""
            if self.ao_mudar:
                self.ao_mudar(self.get(), "")
        self.mostrar()

    def mostrar(self) -> None:
        texto = "" if self.nome_escolhido and self.get() == self.nome_escolhido else self.get()
        todos = self.app.memoria.clientes()
        achados = buscar_clientes(todos, texto)
        self.resultados = achados[:self.MAX_LINHAS]
        preencher(self.arvore, self.resultados)
        if self.resultados:
            alvo = next((i for i, (_n, c) in enumerate(self.resultados) if c == self.cnpj), 0)
            selecionar(self.arvore, alvo)
            mais = f"  ·  mostrando {len(self.resultados)} de {len(achados)}, continue digitando" \
                if len(achados) > len(self.resultados) else ""
            self.lbl_info.configure(text=f"↑ ↓ e Enter para escolher{mais}", text_color=TEXTO_2)
        else:
            self.lbl_info.configure(text=f"Nenhum cliente com \"{texto}\". Enter cadastra um novo.",
                                    text_color=CORES["alerta"][1])
        linhas = max(1, len(self.resultados))
        self.arvore.configure(height=linhas)
        if not self.resultados:
            self.arvore.pack_forget()
        elif not self.arvore.winfo_ismapped():
            self.arvore.pack(fill="x", padx=4, pady=(4, 0), before=self.lbl_info.master)

        topo = self.winfo_toplevel()
        topo.update_idletasks()
        x = self.entrada.winfo_rootx() - topo.winfo_rootx()
        y = self.entrada.winfo_rooty() - topo.winfo_rooty() + self.entrada.winfo_height() + 4
        largura = max(self.winfo_width(), 640)
        altura = (ALTURA_LINHA * len(self.resultados) + 40 if self.resultados else 0) + 48
        x = min(x, topo.winfo_width() - largura - 8)
        self.caixa.configure(width=largura, height=altura)
        self.caixa.place(x=x, y=y)
        self.caixa.lift()

    def fechar(self) -> None:
        self.caixa.place_forget()

    def aberta(self) -> bool:
        return bool(self.caixa.winfo_ismapped())

    def _mover(self, passo: int):
        if not self.aberta():
            self.mostrar()
        elif self.resultados:
            atual = selecionado(self.arvore) or 0
            selecionar(self.arvore, max(0, min(len(self.resultados) - 1, atual + passo)))
        return "break"

    def _enter(self):
        if not self.aberta():
            if self.get() and not self.cnpj:
                self.mostrar()
            return "break"
        i = selecionado(self.arvore)
        if i is not None and self.resultados:
            self.definir(*self.resultados[i])
        elif not self.resultados:
            self._cadastrar()
        return "break"

    def _clique_lista(self, e):
        linha = self.arvore.identify_row(e.y)
        if linha:
            self.definir(*self.resultados[int(linha)])
            self.entrada.focus_set()

    def _dentro(self, widget) -> bool:
        nome = str(widget)
        return nome.startswith(str(self.caixa)) or nome.startswith(str(self))

    def _clique_fora(self, e):
        if self.aberta() and not self._dentro(e.widget):
            self.fechar()

    def _talvez_fechar(self):
        foco = self.focus_get()
        if foco is None or not self._dentro(foco):
            self.fechar()

    # ---- lista completa e cadastro -------------------------------------
    def abrir_lista(self, filtro: str | None = None) -> None:
        self.fechar()
        if filtro is None:
            filtro = "" if self.cnpj else self.get()
        SeletorCliente(self, self.app, self.definir, filtro)

    def _cadastrar(self):
        termo = "" if self.cnpj else self.get()
        self.fechar()
        resultado = DialogoCliente(self, self.app, **dados_da_busca(termo)).escolher()
        if resultado:
            self.app.atualizar_resumo()
            self.definir(*resultado)


class SeletorCliente(Dialogo):
    """Lista completa de clientes com busca; cadastra e corrige daqui mesmo."""

    def __init__(self, master, app, ao_escolher, filtro: str = ""):
        super().__init__(master, "Escolher cliente", 820, 600, redimensionar=True)
        self.app = app
        self.ao_escolher = ao_escolher
        self.clientes: list[tuple[str, str]] = []
        self.visiveis: list[tuple[str, str]] = []

        topo = ctk.CTkFrame(self, fg_color="transparent")
        topo.pack(fill="x", padx=20, pady=(18, 0))
        rotulo(topo, "Escolher cliente", 16, "bold", anchor="w").pack(side="left")
        botao(topo, "+  Novo cliente", self._novo, "primario", height=34).pack(side="right")
        rotulo(self, "Digite parte do nome, do código ou do CNPJ. Use ↑ ↓ e Enter.", 13, cor=TEXTO_2,
               anchor="w").pack(fill="x", padx=20, pady=(0, 8))
        self.busca = ctk.CTkEntry(self, font=(FONTE, 15), height=40, border_color=BORDA,
                                  placeholder_text="Buscar cliente…")
        if filtro:
            self.busca.insert(0, filtro)
        self.busca.pack(fill="x", padx=20)
        self.busca.bind("<KeyRelease>", self._tecla)
        self.busca.bind("<Return>", lambda _e: self._confirmar())
        self.busca.bind("<Down>", lambda _e: self._mover(1))
        self.busca.bind("<Up>", lambda _e: self._mover(-1))

        base = ctk.CTkFrame(self, fg_color="transparent")
        base.pack(fill="x", padx=20, pady=16, side="bottom")
        self.btn_editar = botao(base, "Editar cliente…", self._editar, height=40)
        self.btn_editar.pack(side="left")
        self.lbl_total = rotulo(base, "", 12, cor=TEXTO_2)
        self.lbl_total.pack(side="left", padx=12)
        self.btn_ok = botao(base, "Escolher", self._confirmar, "primario", height=40, width=130)
        self.btn_ok.pack(side="right")
        botao(base, "Cancelar", self.destroy, height=40).pack(side="right", padx=8)

        quadro = ctk.CTkFrame(self, fg_color=SUPERFICIE, border_width=1, border_color=BORDA, corner_radius=8)
        quadro.pack(fill="both", expand=True, padx=20, pady=(10, 0))
        self.lista = tabela_clientes(quadro)
        barra = ctk.CTkScrollbar(quadro, command=self.lista.yview)
        self.lista.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y", padx=2, pady=4)
        self.lista.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=4)
        self.lista.bind("<Double-1>", lambda e: self._confirmar() if self.lista.identify_row(e.y) else None)
        self.lista.bind("<Return>", lambda _e: self._confirmar())

        self._recarregar()
        self.after(150, self._focar)

    def _focar(self):
        self.grab_set()
        self.busca.focus_set()
        self.busca.icursor("end")

    def _tecla(self, evento):
        if evento.keysym not in ("Up", "Down", "Return", "Escape"):
            self._filtrar()

    def _recarregar(self, selecionar_cnpj: str = "") -> None:
        self.clientes = self.app.memoria.clientes()
        self._filtrar(selecionar_cnpj)

    def _filtrar(self, selecionar_cnpj: str = ""):
        self.visiveis = buscar_clientes(self.clientes, self.busca.get())
        preencher(self.lista, self.visiveis)
        if self.visiveis:
            selecionar(self.lista, next((i for i, (_n, c) in enumerate(self.visiveis) if c == selecionar_cnpj), 0))
        tem = bool(self.visiveis)
        self.btn_ok.configure(state="normal" if tem else "disabled")
        self.btn_editar.configure(state="normal" if tem else "disabled")
        if not self.clientes:
            texto = "Nenhum cliente cadastrado. Clique em \"+ Novo cliente\"."
        elif not tem:
            texto = "Nenhum cliente encontrado. Enter cadastra um novo."
        else:
            texto = f"{len(self.visiveis)} de {len(self.clientes)} clientes"
        self.lbl_total.configure(text=texto)

    def _mover(self, passo: int):
        if self.visiveis:
            atual = selecionado(self.lista) or 0
            selecionar(self.lista, max(0, min(len(self.visiveis) - 1, atual + passo)))
        return "break"

    def _novo(self):
        resultado = DialogoCliente(self, self.app, **dados_da_busca(self.busca.get())).escolher()
        if resultado:
            self.app.atualizar_resumo()
            self.ao_escolher(*resultado)
            self.destroy()
        else:
            self._focar()

    def _editar(self):
        i = selecionado(self.lista)
        if i is None:
            return
        nome_completo, cnpj = self.visiveis[i]
        nome, codigo = separar_codigo(nome_completo)
        resultado = DialogoCliente(self, self.app, nome=nome, codigo=codigo, cnpj=cnpj, editando=True).escolher()
        if resultado:
            self._recarregar(resultado[1])
        self._focar()

    def _confirmar(self):
        i = selecionado(self.lista)
        if i is None:
            if not self.visiveis:
                self._novo()
            return
        self.ao_escolher(*self.visiveis[i])
        self.destroy()


class DialogoCliente(Dialogo):
    """Cadastrar ou corrigir um cliente. Salva no programa e no clientes.txt (código e nome, CNPJ embaixo)."""

    def __init__(self, master, app, nome: str = "", codigo: str = "", cnpj: str = "", editando: bool = False):
        titulo = "Editar cliente" if editando else "Novo cliente"
        super().__init__(master, titulo, 560, 420)
        self.app = app
        self.editando = editando
        self.resultado: tuple[str, str] | None = None

        rotulo(self, titulo, 16, "bold", anchor="w").pack(fill="x", padx=24, pady=(20, 0))
        rotulo(self, "Fica salvo no programa e na lista de clientes (clientes.txt).", 13, cor=TEXTO_2,
               anchor="w").pack(fill="x", padx=24)

        form = ctk.CTkFrame(self, fg_color="transparent")
        form.pack(fill="x", padx=24, pady=(16, 0))
        form.grid_columnconfigure((0, 1), weight=1, uniform="campo")
        self.ent_nome = self._campo(form, 0, 0, "Nome do cliente *", nome, "Ex.: Mercado Exemplo", colunas=2)
        self.ent_codigo = self._campo(form, 2, 0, "Código (opcional)", formatar_codigo(codigo) or codigo,
                                      "Ex.: 207.054")
        self.ent_cnpj = self._campo(form, 2, 1, "CNPJ *", formatar_cnpj(cnpj) if validar_cnpj(cnpj) else cnpj,
                                    "00.000.000/0000-00")
        if editando:   # o CNPJ identifica o cliente; CNPJ errado = cadastrar outro
            self.ent_cnpj.configure(state="disabled", text_color=TEXTO_2)

        self.lbl_msg = rotulo(self, "", 12, anchor="w", justify="left", wraplength=500)
        self.lbl_msg.pack(fill="x", padx=24, pady=(10, 0))
        self.rodape("Salvar cliente", self._salvar)

        for campo in (self.ent_nome, self.ent_codigo, self.ent_cnpj):
            campo.bind("<Return>", lambda _e: self._salvar())
        self.ent_cnpj.bind("<KeyRelease>", lambda _e: self._conferir_cnpj())
        self.ent_cnpj.bind("<FocusOut>", lambda _e: self._formatar(self.ent_cnpj, validar_cnpj, formatar_cnpj))
        self.ent_codigo.bind("<FocusOut>", lambda _e: self._formatar(self.ent_codigo, codigo_valido, formatar_codigo))
        self._conferir_cnpj()
        primeiro = next((c for c in (self.ent_nome, self.ent_codigo, self.ent_cnpj)
                         if not c.get().strip() and c.cget("state") != "disabled"), self.ent_nome)
        self.after(150, lambda: (self.grab_set(), primeiro.focus_set()))

    @staticmethod
    def _campo(form, linha: int, coluna: int, titulo: str, valor: str, exemplo: str, colunas: int = 1):
        titulo_campo(form, titulo).grid(row=linha, column=coluna, columnspan=colunas, sticky="w",
                                        padx=(0 if coluna == 0 else 12, 0), pady=(8, 2))
        entrada = ctk.CTkEntry(form, height=40, font=(FONTE, 14), border_color=BORDA, placeholder_text=exemplo)
        if valor:
            entrada.insert(0, valor)
        entrada.grid(row=linha + 1, column=coluna, columnspan=colunas, sticky="ew",
                     padx=(0 if coluna == 0 else 12, 0))
        return entrada

    @staticmethod
    def _formatar(campo, valido, formatar):
        texto = campo.get().strip()
        if texto and valido(texto) and campo.cget("state") != "disabled":
            campo.delete(0, "end")
            campo.insert(0, formatar(texto))

    def _conferir_cnpj(self):
        """Mostra na hora se o CNPJ confere (dígitos verificadores) e se já está cadastrado."""
        digitos = apenas_digitos(self.ent_cnpj.get())
        if self.editando or len(digitos) < 14:
            self.lbl_msg.configure(text="")
            return
        if not validar_cnpj(digitos):
            self.lbl_msg.configure(text="✕  CNPJ inválido: confira os números.", text_color=CORES["erro"][1])
            return
        existente = self._existente(digitos)
        if existente:
            self.lbl_msg.configure(text=f"⚠  Esse CNPJ já está cadastrado como \"{existente}\". "
                                        "Salvar troca o cadastro.", text_color=CORES["alerta"][1])
        else:
            self.lbl_msg.configure(text="✓  CNPJ válido.", text_color=CORES["ok"][1])

    def _existente(self, cnpj: str) -> str | None:
        return next((n for n, c in self.app.memoria.clientes() if apenas_digitos(c) == apenas_digitos(cnpj)), None)

    def _salvar(self):
        nome = " ".join(self.ent_nome.get().split())
        codigo = self.ent_codigo.get().strip()
        cnpj = self.ent_cnpj.get().strip()
        erros = []
        if not nome:
            erros.append("Preencha o nome do cliente.")
        elif "(" in nome or ")" in nome:
            erros.append("Não use parênteses no nome: o código vai no campo Código.")
        if not codigo_valido(codigo):
            erros.append("Código: só números, com pelo menos 4 dígitos (ex.: 207.054).")
        if not validar_cnpj(cnpj):
            erros.append("CNPJ inválido: confira os números.")
        if erros:
            self.lbl_msg.configure(text="✕  " + "\n✕  ".join(erros), text_color=CORES["erro"][1])
            return

        cnpj = formatar_cnpj(cnpj)
        existente = self._existente(cnpj)
        completo = juntar_codigo(nome, codigo)
        if existente and not self.editando and existente != completo and not messagebox.askyesno(
                "CNPJ já cadastrado", f"Esse CNPJ já está cadastrado como \"{existente}\".\n\n"
                                      f"Trocar para \"{completo}\"?", parent=self):
            return
        self.app.memoria.salvar_cliente(completo, cnpj)
        try:
            salvar_no_txt(self.app.arquivo_clientes, nome, codigo, cnpj)
        except OSError as e:
            messagebox.showwarning("clientes.txt", "O cliente foi salvo no programa, mas não consegui gravar "
                                                   f"no arquivo:\n{self.app.arquivo_clientes}\n\n{e}", parent=self)
        self.resultado = (completo, cnpj)
        self.destroy()

    def escolher(self) -> tuple[str, str] | None:
        self.wait_window()
        return self.resultado
