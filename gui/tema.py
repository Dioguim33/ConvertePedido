"""Cores, fontes e peças visuais usadas em todas as telas."""
import customtkinter as ctk

FONTE = "Segoe UI"

FUNDO = "#f3f5f8"
SUPERFICIE = "#ffffff"
BORDA = "#e2e6ec"
TEXTO = "#1f2937"
TEXTO_2 = "#6b7280"
HOVER_CLARO = "#eef2f7"

PRIMARIA = "#2563eb"
PRIMARIA_HOVER = "#1d4ed8"
SUCESSO = "#16a34a"
SUCESSO_HOVER = "#15803d"

LATERAL = "#0f172a"
LATERAL_ATIVO = "#1e293b"
LATERAL_TEXTO = "#cbd5e1"
LATERAL_TEXTO_2 = "#64748b"

# fundo das linhas da tabela (iguais aos selos, para a legenda bater com a tabela)
AMARELO = "#fff1b8"    # produto novo / conferir
VERMELHO = "#ffd4d4"   # quantidade não fecha / sem produto
EDITAVEL = "#eef4ff"   # colunas que ele pode editar

# (fundo, texto) dos selos e avisos
CORES = {
    "neutro": ("#eef2f7", TEXTO),
    "info": ("#e0ecff", "#1e40af"),
    "ok": ("#dcfce7", "#166534"),
    "alerta": (AMARELO, "#854d0e"),
    "erro": (VERMELHO, "#991b1b"),
}

ESTILO_TABELA = dict(
    font=(FONTE, 12, "normal"), header_font=(FONTE, 11, "bold"), index_font=(FONTE, 10, "normal"),
    default_row_height=30, default_header_height=34,
    table_bg=SUPERFICIE, table_grid_fg="#edf0f4", header_bg="#f8fafc", header_fg=TEXTO_2,
    header_grid_fg=BORDA, index_bg="#f8fafc", index_fg=TEXTO_2, index_grid_fg=BORDA,
    top_left_bg="#f8fafc", outline_thickness=0,
    table_selected_cells_bg="#dbeafe", table_selected_cells_border_fg=PRIMARIA,
    table_selected_rows_bg="#dbeafe", table_selected_rows_border_fg=PRIMARIA,
    header_selected_cells_bg="#dbeafe", index_selected_cells_bg="#dbeafe",
    show_x_scrollbar=True,
)


def botao(master, texto: str, comando=None, tipo: str = "secundario", **kw) -> ctk.CTkButton:
    """tipo: primario (azul), sucesso (verde, ação final), secundario (branco), texto (só o texto)."""
    estilos = {
        "primario": dict(fg_color=PRIMARIA, hover_color=PRIMARIA_HOVER, text_color="white"),
        "sucesso": dict(fg_color=SUCESSO, hover_color=SUCESSO_HOVER, text_color="white"),
        "secundario": dict(fg_color=SUPERFICIE, hover_color=HOVER_CLARO, text_color=TEXTO,
                           border_width=1, border_color=BORDA),
        "texto": dict(fg_color="transparent", hover_color=HOVER_CLARO, text_color=PRIMARIA),
    }
    destaque = tipo in ("primario", "sucesso")
    opcoes = dict(height=36, corner_radius=8, font=(FONTE, 13, "bold" if destaque else "normal"),
                  text_color_disabled="#9ca3af")
    opcoes.update(estilos[tipo])
    opcoes.update(kw)
    return ctk.CTkButton(master, text=texto, command=comando, **opcoes)


def cartao(master, **kw) -> ctk.CTkFrame:
    return ctk.CTkFrame(master, fg_color=SUPERFICIE, corner_radius=10, border_width=1,
                        border_color=BORDA, **kw)


def rotulo(master, texto: str, tamanho: int = 13, peso: str = "normal", cor: str = TEXTO, **kw):
    return ctk.CTkLabel(master, text=texto, font=(FONTE, tamanho, peso), text_color=cor, **kw)


def titulo_campo(master, texto: str):
    """Título pequeno em cima de um campo (CLIENTE, CNPJ...)."""
    return rotulo(master, texto.upper(), 10, "bold", TEXTO_2, anchor="w")


class Selo(ctk.CTkLabel):
    """Contador colorido (ex.: "5 novos"). Clicável quando recebe ao_clicar."""

    def __init__(self, master, tipo: str = "neutro", ao_clicar=None):
        fundo, cor = CORES[tipo]
        super().__init__(master, text="", fg_color=fundo, text_color=cor, corner_radius=14, height=28,
                         font=(FONTE, 12, "bold"), padx=12)
        if ao_clicar:
            self.configure(cursor="hand2")
            self.bind("<Button-1>", lambda _e: ao_clicar())


class Aviso(ctk.CTkFrame):
    """Faixa de mensagem (sucesso, alerta...) com um botão de ação opcional."""

    def __init__(self, master, padrao: str = ""):
        super().__init__(master, corner_radius=8, fg_color="transparent")
        self.padrao = padrao
        self.lbl = rotulo(self, padrao, 12, cor=TEXTO_2, anchor="w", justify="left", wraplength=900)
        self.lbl.pack(side="left", fill="x", expand=True, padx=12, pady=6)
        self.btn = botao(self, "", tipo="texto", height=28)

    def mostrar(self, texto: str, tipo: str = "info", acao: tuple[str, object] | None = None) -> None:
        fundo, cor = CORES[tipo]
        self.configure(fg_color=fundo)
        self.lbl.configure(text=texto, text_color=cor, font=(FONTE, 12, "bold"))
        if acao:
            self.btn.configure(text=acao[0], command=acao[1], text_color=cor)
            self.btn.pack(side="right", padx=6)
        else:
            self.btn.pack_forget()

    def limpar(self) -> None:
        self.configure(fg_color="transparent")
        self.lbl.configure(text=self.padrao, text_color=TEXTO_2, font=(FONTE, 12, "normal"))
        self.btn.pack_forget()


class Dialogo(ctk.CTkToplevel):
    """Janela modal padrão: fundo branco, Esc fecha, centralizada sobre o programa."""

    def __init__(self, master, titulo: str, largura: int, altura: int, redimensionar: bool = False):
        super().__init__(master, fg_color=SUPERFICIE)
        self.title(titulo)
        dono = master.winfo_toplevel()
        x = dono.winfo_rootx() + max(0, (dono.winfo_width() - largura) // 2)
        y = dono.winfo_rooty() + max(0, (dono.winfo_height() - altura) // 3)
        self.geometry(f"{largura}x{altura}+{x}+{y}")
        self.resizable(redimensionar, redimensionar)
        self.transient(dono)
        self.bind("<Escape>", lambda _e: self.destroy())

    def rodape(self, texto_ok: str, comando_ok, tipo: str = "sucesso") -> ctk.CTkButton:
        base = ctk.CTkFrame(self, fg_color="transparent")
        base.pack(fill="x", padx=20, pady=16, side="bottom")
        ok = botao(base, texto_ok, comando_ok, tipo, height=40, width=170)
        ok.pack(side="right")
        botao(base, "Cancelar", self.destroy, height=40).pack(side="right", padx=8)
        return ok
