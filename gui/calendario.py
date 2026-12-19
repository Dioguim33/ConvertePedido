"""Campo de data com calendário (sem biblioteca extra): clica no campo ou no ícone e escolhe o dia."""
import calendar
import re
from datetime import date, timedelta

import customtkinter as ctk

from gui.tema import BORDA, CORES, FONTE, HOVER_CLARO, PRIMARIA, PRIMARIA_HOVER, SUPERFICIE, TEXTO, TEXTO_2, botao

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]
DIAS_SEMANA = ["D", "S", "T", "Q", "Q", "S", "S"]   # começa no domingo, como no calendário de parede
DIA_SEMANA_CURTO = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def ler_data(texto: str, hoje: date | None = None) -> date | None:
    """Aceita '19/12/2026', '19-12-26', '19/12' ou '19-12' (sem ano = ano atual)."""
    hoje = hoje or date.today()
    m = re.fullmatch(r"\s*(\d{1,2})\s*[/.-]\s*(\d{1,2})(?:\s*[/.-]\s*(\d{2}|\d{4}))?\s*", texto or "")
    if not m:
        return None
    dia, mes = int(m.group(1)), int(m.group(2))
    ano = int(m.group(3)) if m.group(3) else hoje.year
    if ano < 100:
        ano += 2000
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def icone_calendario(tamanho: int = 18, cor: str = TEXTO_2) -> ctk.CTkImage:
    """Desenha o ícone (evita depender de arquivo de imagem ou de emoji)."""
    from PIL import Image, ImageDraw

    escala = 4
    t = tamanho * escala
    img = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    traco = 2 * escala
    d.rounded_rectangle([traco, 3 * escala + traco, t - traco, t - traco], radius=3 * escala, outline=cor, width=traco)
    d.line([traco, 8 * escala, t - traco, 8 * escala], fill=cor, width=traco)
    for x in (6 * escala, t - 6 * escala):
        d.line([x, escala, x, 6 * escala], fill=cor, width=traco)
    for linha in range(2):
        for coluna in range(3):
            x = 5 * escala + coluna * 4 * escala
            y = 11 * escala + linha * 3.5 * escala
            d.rectangle([x, y, x + 2 * escala, y + 2 * escala], fill=cor)
    img = img.resize((tamanho, tamanho), Image.LANCZOS)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(tamanho, tamanho))


class CampoData(ctk.CTkFrame):
    """Mostra 19/12/2026 e devolve em get() o formato dos nomes de arquivo ('19-12')."""

    def __init__(self, master, inicial: date | None = None, largura: int = 150):
        super().__init__(master, fg_color="transparent")
        self.data: date | None = inicial or date.today()
        self.entrada = ctk.CTkEntry(self, width=largura, height=36, font=(FONTE, 13), border_color=BORDA,
                                    justify="center", placeholder_text="dd/mm/aaaa")
        self.entrada.pack(side="left")
        self.btn = ctk.CTkButton(self, text="", image=icone_calendario(), width=36, height=36, corner_radius=8,
                                 fg_color=SUPERFICIE, hover_color=HOVER_CLARO, border_width=1, border_color=BORDA,
                                 command=self.abrir)
        self.btn.pack(side="left", padx=(4, 0))
        self.entrada.bind("<Button-1>", lambda _e: self.after(10, self.abrir))
        self.entrada.bind("<Down>", lambda _e: self.abrir())
        self.entrada.bind("<FocusOut>", lambda _e: self._ler_digitado())
        self.entrada.bind("<Return>", lambda _e: self._ler_digitado())
        self._mostrar()

    def _mostrar(self) -> None:
        self.entrada.delete(0, "end")
        if self.data:
            self.entrada.insert(0, self.data.strftime("%d/%m/%Y"))
        self.entrada.configure(border_color=BORDA)

    def _ler_digitado(self) -> None:
        texto = self.entrada.get().strip()
        if not texto:
            return
        lida = ler_data(texto)
        if lida:
            self.data = lida
            self._mostrar()
        else:
            self.data = None
            self.entrada.configure(border_color=CORES["erro"][1])

    def definir(self, d: date) -> None:
        self.data = d
        self._mostrar()

    def get(self) -> str:
        """'19-12': é assim que a data vai no nome da pasta e das planilhas."""
        self._ler_digitado()
        return self.data.strftime("%d-%m") if self.data else ""

    def abrir(self) -> None:
        if getattr(self, "_popup", None) and self._popup.winfo_exists():
            return
        self._ler_digitado()
        self._popup = Calendario(self, self.data or date.today(), self.definir)


class Calendario(ctk.CTkToplevel):
    """Calendário que abre embaixo do campo. Clique fora ou Esc fecha."""

    def __init__(self, campo: CampoData, selecionada: date, ao_escolher):
        super().__init__(campo, fg_color=SUPERFICIE)
        self.withdraw()
        self.overrideredirect(True)
        self.campo = campo
        self.ao_escolher = ao_escolher
        self.selecionada = selecionada
        self.foco = selecionada          # dia destacado ao navegar pelo teclado
        self.mes = date(selecionada.year, selecionada.month, 1)

        borda = ctk.CTkFrame(self, fg_color=SUPERFICIE, border_width=1, border_color=BORDA, corner_radius=10)
        borda.pack(fill="both", expand=True)
        topo = ctk.CTkFrame(borda, fg_color="transparent")
        topo.pack(fill="x", padx=10, pady=(10, 4))
        seta = dict(width=32, height=32, corner_radius=8, fg_color="transparent", hover_color=HOVER_CLARO,
                    text_color=TEXTO, font=(FONTE, 16, "bold"))
        ctk.CTkButton(topo, text="‹", command=lambda: self._trocar_mes(-1), **seta).pack(side="left")
        ctk.CTkButton(topo, text="›", command=lambda: self._trocar_mes(1), **seta).pack(side="right")
        self.lbl_mes = ctk.CTkLabel(topo, text="", font=(FONTE, 14, "bold"), text_color=TEXTO)
        self.lbl_mes.pack(side="left", expand=True)

        self.grade = ctk.CTkFrame(borda, fg_color="transparent")
        self.grade.pack(padx=10)
        for c, letra in enumerate(DIAS_SEMANA):
            ctk.CTkLabel(self.grade, text=letra, width=36, font=(FONTE, 11, "bold"),
                         text_color=TEXTO_2).grid(row=0, column=c)
        self.botoes = []
        for linha in range(6):
            for c in range(7):
                b = ctk.CTkButton(self.grade, text="", width=36, height=32, corner_radius=8, font=(FONTE, 12))
                b.grid(row=linha + 1, column=c, padx=1, pady=1)
                self.botoes.append(b)

        base = ctk.CTkFrame(borda, fg_color="transparent")
        base.pack(fill="x", padx=10, pady=(6, 10))
        hoje = date.today()
        botao(base, f"Hoje · {hoje.strftime('%d/%m')}", lambda: self._escolher(hoje), "texto", height=30).pack(
            side="left")
        botao(base, "Fechar", self.destroy, "texto", height=30, text_color=TEXTO_2).pack(side="right")

        self._desenhar()
        self.update_idletasks()
        x = campo.winfo_rootx() + campo.winfo_width() - self.winfo_reqwidth()
        y = campo.winfo_rooty() + campo.winfo_height() + 4
        self.geometry(f"+{max(0, x)}+{y}")
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)

        for tecla, passo in [("<Left>", -1), ("<Right>", 1), ("<Up>", -7), ("<Down>", 7)]:
            self.bind(tecla, lambda _e, p=passo: self._mover(timedelta(days=p)))
        self.bind("<Prior>", lambda _e: self._trocar_mes(-1, mover_foco=True))
        self.bind("<Next>", lambda _e: self._trocar_mes(1, mover_foco=True))
        self.bind("<Return>", lambda _e: self._escolher(self.foco))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Button-1>", self._clique_fora, add="+")
        self.after(50, self._capturar)

    def _capturar(self):
        if self.winfo_exists():
            self.focus_force()
            self.grab_set()   # cliques fora chegam aqui e fecham o calendário

    def _clique_fora(self, e):
        x, y = e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty()
        if not (0 <= x < self.winfo_width() and 0 <= y < self.winfo_height()):
            self.destroy()

    def _trocar_mes(self, passo: int, mover_foco: bool = False):
        ano, mes = divmod(self.mes.year * 12 + self.mes.month - 1 + passo, 12)
        self.mes = date(ano, mes + 1, 1)
        if mover_foco:
            ultimo = calendar.monthrange(self.mes.year, self.mes.month)[1]
            self.foco = self.mes.replace(day=min(self.foco.day, ultimo))
        self._desenhar()

    def _mover(self, passo: timedelta):
        self.foco += passo
        self.mes = date(self.foco.year, self.foco.month, 1)
        self._desenhar()

    def _desenhar(self):
        self.lbl_mes.configure(text=f"{MESES[self.mes.month - 1]} {self.mes.year}")
        hoje = date.today()
        dias = calendar.Calendar(firstweekday=6).itermonthdates(self.mes.year, self.mes.month)
        for b, d in zip(self.botoes, list(dias) + [None] * 42):
            if d is None:
                b.configure(text="", state="disabled", fg_color="transparent", border_width=0)
                continue
            fora = d.month != self.mes.month
            if d == self.selecionada:
                estilo = dict(fg_color=PRIMARIA, hover_color=PRIMARIA_HOVER, text_color="white",
                              font=(FONTE, 12, "bold"))
            else:
                estilo = dict(fg_color="transparent", hover_color=HOVER_CLARO,
                              text_color="#c0c6cf" if fora else (PRIMARIA if d == hoje else TEXTO),
                              font=(FONTE, 12, "bold" if d == hoje else "normal"))
            destaque = d == self.foco and d != self.selecionada
            b.configure(text=str(d.day), state="normal", command=lambda d=d: self._escolher(d),
                        border_width=1 if destaque or d == hoje else 0,
                        border_color=PRIMARIA if destaque else BORDA, **estilo)

    def _escolher(self, d: date):
        self.ao_escolher(d)
        self.destroy()
