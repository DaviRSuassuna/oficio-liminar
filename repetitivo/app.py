import argparse
from datetime import date
import json
import os
import tkinter as tk
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk

from docx.opc.exceptions import PackageNotFoundError

from .atalho import ICONE, criar_atalho, criar_atalho_programa
from .eproc import E_PROC_HOST, SEM_ABAS, ler_processo, listar_abas
from .extracao import extrair_campos
from .oficio import CAMPOS, MARCADOR, caminho_nomeado, preencher, validar_data
from .simulador import HOST


TITULO = "Ofício de Liminar - SEFAZ"


def campo_vazio(valor):
    return valor.strip() in ("", MARCADOR)


def proximo_numero(ultimo):
    if ultimo.isascii() and ultimo.isdecimal():
        return str(int(ultimo) + 1).zfill(len(ultimo))
    return ""


def campos_para_preencher(atuais, leitura):
    return {
        campo: valor for campo, valor in leitura.items()
        if valor and not campo_vazio(valor) and campo_vazio(atuais[campo])
    }


class Aplicativo(ttk.Frame):
    def __init__(self, janela, host=E_PROC_HOST):
        super().__init__(janela, padding=16)
        self.pack(fill="both", expand=True)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        self.host = host
        self.modelo = tk.StringVar()
        self.pasta = tk.StringVar()
        self.status = tk.StringVar(value="Pronto")
        self.resultados = Queue()
        self.abas = []
        self.campos = {}
        self.valores = {}
        self.nome = tk.StringVar(value=f"Oficio - {MARCADOR}")
        self.numero_oficio = tk.StringVar()
        self.sgd = tk.StringVar()
        self.data = tk.StringVar()
        self.ultimos_numeros = {"numero_oficio": "", "sgd": ""}
        appdata = os.environ.get("APPDATA")
        self.config = Path(appdata) / "Repetitivo" / "config.json" if appdata else None

        cabecalho = ttk.Frame(self)
        cabecalho.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(cabecalho, text=TITULO, style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(
            cabecalho, text="Abra o processo no Chrome e revise os campos antes de gerar o Word."
        ).pack(anchor="w")

        menu = tk.Menu(janela)
        ferramentas = tk.Menu(menu, tearoff=False)
        ferramentas.add_command(label="Criar atalho do Chrome", command=self.criar_atalho)
        ferramentas.add_command(label="Criar atalho do programa", command=self.criar_atalho_programa)
        ferramentas.add_command(label="Abrir pasta de saída", command=self.abrir_pasta)
        menu.add_cascade(label="Ferramentas", menu=ferramentas)
        janela.configure(menu=menu)

        selecao = ttk.LabelFrame(self, text="1. Modelo", padding=(10, 6))
        selecao.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        selecao.columnconfigure(1, weight=1)
        self.seletor(selecao, 0, "Modelo Word", self.modelo, self.escolher_modelo)
        leitura = ttk.LabelFrame(self, text="2. Processo no Chrome", padding=(10, 6))
        leitura.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        self.seletor_abas = ttk.Combobox(leitura, state="readonly")
        self.seletor_abas.pack(fill="x", pady=2)
        self.ajuda_aba = ttk.Label(leitura)
        self.ajuda_aba.pack(anchor="w")
        self.seletor_abas.bind("<<ComboboxSelected>>", self.exibir_ajuda_aba)
        botoes_leitura = ttk.Frame(leitura)
        botoes_leitura.pack(anchor="w", pady=(4, 0))
        self.botao_atualizar = ttk.Button(
            botoes_leitura, text="Atualizar abas", command=self.atualizar_abas
        )
        self.botao_atualizar.pack(side="left", padx=(0, 6))
        self.botao_ler = ttk.Button(
            botoes_leitura, text="Ler processo", style="Principal.TButton", command=self.ler
        )
        self.botao_ler.pack(side="left")

        etapa = ttk.LabelFrame(self, text="3. Conferir e gerar", padding=(10, 6))
        etapa.grid(row=3, column=0, sticky="nsew")
        etapa.columnconfigure(0, weight=1)
        etapa.rowconfigure(0, weight=1)
        fundo = ttk.Style().lookup("TFrame", "background")
        self.canvas = tk.Canvas(etapa, highlightthickness=0, background=fundo)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        barra = ttk.Scrollbar(etapa, orient="vertical", command=self.canvas.yview)
        barra.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=barra.set)
        revisao = ttk.Frame(self.canvas)
        conteudo = self.canvas.create_window((0, 0), window=revisao, anchor="nw")
        self.canvas.bind(
            "<Configure>", lambda evento: self.canvas.itemconfigure(conteudo, width=evento.width)
        )
        revisao.bind(
            "<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        janela.bind("<MouseWheel>", self.rolar_revisao)

        revisao.columnconfigure(1, weight=1)
        dados = ttk.LabelFrame(revisao, text="Dados do ofício", padding=(10, 6))
        dados.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        dados.columnconfigure(1, weight=1)
        self.botao_limpar = ttk.Button(dados, text="Limpar", command=self.limpar)
        self.botao_limpar.grid(row=0, column=2, padx=(8, 0), sticky="ne")
        for linha, (rotulo, variavel) in enumerate(
            (("Nº do ofício", self.numero_oficio), ("Nº SGD", self.sgd), ("Data", self.data))
        ):
            ttk.Label(dados, text=rotulo).grid(row=linha, column=0, sticky="w", padx=(0, 10))
            ttk.Entry(dados, textvariable=variavel).grid(row=linha, column=1, sticky="ew", pady=2)

        for linha, (campo, rotulo) in enumerate(CAMPOS.items(), start=1):
            ttk.Label(revisao, text=rotulo).grid(
                row=linha, column=0, sticky="nw", padx=(0, 10), pady=2
            )
            if campo == "dispositivo":
                entrada = tk.Text(revisao, height=8, width=35, wrap="word",
                                  font="TkDefaultFont", undo=True)
                entrada.bind("<<Modified>>", self.dispositivo_alterado)
                entrada.bind("<MouseWheel>", self.rolar_revisao)
            else:
                variavel = self.valores[campo] = tk.StringVar()
                entrada = ttk.Entry(revisao, textvariable=variavel)
                variavel.trace_add("write", lambda *_, nome=campo: self.destacar(nome))
            entrada.grid(row=linha, column=1, sticky="nsew", pady=2)
            ttk.Button(revisao, text="Copiar", command=lambda nome=campo: self.copiar(nome)).grid(
                row=linha, column=2, sticky="ne", padx=(6, 0), pady=2
            )
            self.campos[campo] = entrada
            self.destacar(campo)

        acoes = ttk.Frame(self)
        acoes.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        acoes.columnconfigure(1, weight=1)
        ttk.Label(acoes, text="Nome do arquivo").grid(row=0, column=0, padx=(0, 8))
        ttk.Entry(acoes, textvariable=self.nome).grid(row=0, column=1, sticky="ew")
        self.botao_gerar = ttk.Button(
            acoes, text="Gerar ofício", style="Principal.TButton", command=self.gerar
        )
        self.botao_gerar.grid(row=0, column=2, padx=6)
        ttk.Button(acoes, text="Abrir pasta", command=self.abrir_pasta).grid(row=0, column=3)

        destino = ttk.Frame(self)
        destino.grid(row=5, column=0, sticky="ew", pady=(4, 0))
        destino.columnconfigure(0, weight=1)
        self.rotulo_pasta = ttk.Label(destino, text="Salvando em: selecione uma pasta")
        self.rotulo_pasta.grid(row=0, column=0, sticky="w")
        ttk.Button(destino, text="Alterar", command=self.escolher_pasta).grid(row=0, column=1)
        self.pasta.trace_add("write", self.exibir_pasta)
        self.barra_status = ttk.Label(self, textvariable=self.status)
        self.barra_status.grid(row=6, column=0, sticky="ew", pady=(8, 0))
        self.bind("<Configure>", self.ajustar_status)
        self.carregar_config()
        self.sugerir_dados_oficio()
        janela.protocol("WM_DELETE_WINDOW", self.fechar)
        self.atualizar_abas()

    def rolar_revisao(self, evento):
        widget = self.winfo_containing(evento.x_root, evento.y_root)
        while widget is not None:
            if widget is self.canvas:
                passos = int(evento.delta / 120) or (1 if evento.delta > 0 else -1)
                if evento.delta:
                    self.canvas.yview_scroll(-passos, "units")
                return "break"
            widget = widget.master

    def ajustar_status(self, evento):
        self.barra_status.configure(wraplength=max(1, evento.width - 32))
        self.rotulo_pasta.configure(wraplength=max(1, evento.width - 140))

    def exibir_pasta(self, *_):
        pasta = self.pasta.get() or "selecione uma pasta"
        self.rotulo_pasta.configure(text=f"Salvando em: {pasta}")

    def carregar_config(self):
        if self.config is None:
            return
        try:
            dados = json.loads(self.config.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            self.mostrar_status("Não foi possível carregar o modelo e a pasta salvos.", erro=True)
            return
        if isinstance(dados, dict):
            for chave, variavel in (("modelo", self.modelo), ("pasta", self.pasta)):
                if isinstance(dados.get(chave), str):
                    variavel.set(dados[chave])
            for chave in self.ultimos_numeros:
                if isinstance(dados.get(chave), str):
                    self.ultimos_numeros[chave] = dados[chave]

    def sugerir_dados_oficio(self):
        self.numero_oficio.set(proximo_numero(self.ultimos_numeros["numero_oficio"]))
        self.sgd.set(proximo_numero(self.ultimos_numeros["sgd"]))
        self.data.set(date.today().strftime("%d/%m/%Y"))

    def limpar(self):
        self.sugerir_dados_oficio()
        for campo in self.campos:
            self.preencher_campo(campo, "")
        self.nome.set(f"Oficio - {MARCADOR}")
        self.mostrar_status("Pronto")

    def salvar_config(self):
        if self.config is not None:
            try:
                self.config.parent.mkdir(parents=True, exist_ok=True)
                dados = {
                    "modelo": self.modelo.get(), "pasta": self.pasta.get(), **self.ultimos_numeros
                }
                self.config.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
            except OSError:
                messagebox.showwarning("Configuração", "Não foi possível salvar o modelo e a pasta.")

    def fechar(self):
        self.salvar_config()
        self.winfo_toplevel().destroy()

    def mostrar_status(self, texto, *, erro=False):
        self.barra_status.configure(style="Erro.TLabel" if erro else "TLabel")
        self.status.set(texto)

    def seletor(self, pai, linha, rotulo, variavel, comando):
        ttk.Label(pai, text=rotulo).grid(row=linha, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(pai, textvariable=variavel).grid(row=linha, column=1, sticky="ew", pady=2)
        ttk.Button(pai, text="Escolher…", command=comando).grid(
            row=linha, column=2, padx=(6, 0), pady=2
        )

    def criar_atalho(self):
        try:
            criar_atalho()
        except RuntimeError as erro:
            self.mostrar_status(str(erro), erro=True)
        else:
            self.mostrar_status("Atalho Chrome eproc criado na Área de Trabalho.")

    def criar_atalho_programa(self):
        try:
            criar_atalho_programa()
        except RuntimeError as erro:
            self.mostrar_status(str(erro), erro=True)
        else:
            self.mostrar_status("Atalho Ofício Liminar criado na Área de Trabalho.")

    def escolher_modelo(self):
        caminho = filedialog.askopenfilename(filetypes=[("Modelo Word", "*.docx")])
        if caminho:
            self.modelo.set(caminho)

    def escolher_pasta(self):
        caminho = filedialog.askdirectory(initialdir=self.pasta.get() or None)
        if caminho:
            self.pasta.set(caminho)
            self.salvar_config()

    def valor_campo(self, campo):
        entrada = self.campos[campo]
        return entrada.get("1.0", "end-1c") if campo == "dispositivo" else entrada.get()

    def destacar(self, campo):
        entrada = self.campos[campo]
        vazio = campo_vazio(self.valor_campo(campo))
        if campo == "dispositivo":
            entrada.configure(background="#fff4c2" if vazio else "white")
        else:
            entrada.configure(style="Vazio.TEntry" if vazio else "TEntry")

    def dispositivo_alterado(self, evento):
        if evento.widget.edit_modified():
            self.destacar("dispositivo")
            evento.widget.edit_modified(False)

    def copiar(self, campo):
        self.clipboard_clear()
        self.clipboard_append(self.valor_campo(campo))

    def ocupar_leitura(self, ocupado):
        estado = ["disabled"] if ocupado else ["!disabled"]
        for controle in (self.botao_ler, self.botao_atualizar, self.seletor_abas):
            controle.state(estado)

    def atualizar_abas(self, *, ler_depois=False):
        indice = self.seletor_abas.current()
        aba_anterior = self.abas[indice].id if indice >= 0 else None
        self.ocupar_leitura(True)
        self.mostrar_status("Buscando abas do Chrome...")
        self.iniciar_busca(listar_abas, lambda resultado: self.exibir_abas(
            resultado, aba_anterior, ler_depois
        ))

    def exibir_abas(self, resultado, aba_anterior, ler_depois):
        self.ocupar_leitura(False)
        self.abas = [] if isinstance(resultado, str) else resultado
        self.seletor_abas.set("")
        self.seletor_abas.configure(values=[aba.rotulo for aba in self.abas])
        self.exibir_ajuda_aba()
        if isinstance(resultado, str):
            self.mostrar_status(resultado, erro=True)
        elif not self.abas:
            self.mostrar_status(SEM_ABAS)
        else:
            indice = next(
                (indice for indice, aba in enumerate(self.abas) if aba.id == aba_anterior),
                0,
            )
            self.seletor_abas.current(indice)
            self.exibir_ajuda_aba()
            if ler_depois:
                self.ler()
            else:
                tem_processo = any(aba.eh_processo or aba.eh_pdf for aba in self.abas)
                self.mostrar_status("Pronto" if tem_processo else SEM_ABAS)

    def exibir_ajuda_aba(self, _evento=None):
        indice = self.seletor_abas.current()
        texto = ""
        if indice >= 0:
            aba = self.abas[indice]
            if aba.eh_pdf:
                texto = "A aba selecionada é um PDF."
            elif aba.eh_processo:
                texto = "A aba selecionada é uma página de detalhes do processo."
            else:
                texto = "Selecione uma aba de processo ou de PDF para ler."
        self.ajuda_aba.configure(text=texto)

    def ler(self):
        if not self.abas:
            self.atualizar_abas(ler_depois=True)
            return
        aba = self.abas[self.seletor_abas.current()].id
        self.ocupar_leitura(True)
        self.botao_gerar.state(["disabled"])
        self.botao_limpar.state(["disabled"])
        self.mostrar_status("Lendo processo...")
        self.iniciar_busca(
            lambda host: extrair_campos(*ler_processo(host=host, aba=aba)), self.exibir_leitura
        )

    def iniciar_busca(self, operacao, exibir):
        Thread(target=self.buscar_em_segundo_plano, args=(operacao,), daemon=True).start()
        self.after(100, self.conferir_busca, exibir)

    def buscar_em_segundo_plano(self, operacao):
        try:
            self.resultados.put(operacao(self.host))
        except RuntimeError as erro:
            self.resultados.put(str(erro))
        except Exception:
            self.resultados.put("Ocorreu um erro ao consultar o Chrome.")

    def conferir_busca(self, exibir):
        try:
            resultado = self.resultados.get_nowait()
        except Empty:
            self.after(100, self.conferir_busca, exibir)
            return
        exibir(resultado)

    def exibir_leitura(self, resultado):
        self.ocupar_leitura(False)
        self.botao_gerar.state(["!disabled"])
        self.botao_limpar.state(["!disabled"])
        if isinstance(resultado, str):
            self.mostrar_status(resultado, erro=True)
            return

        atuais = {campo: self.valor_campo(campo) for campo in CAMPOS}
        novos = campos_para_preencher(atuais, resultado)
        for campo, valor in novos.items():
            self.preencher_campo(campo, valor)
        if "autos" in novos:
            self.nome.set(f"Oficio - {novos['autos']}")
        faltantes = sum(campo_vazio(valor) for valor in (atuais | novos).values())
        if novos:
            rotulos = ", ".join(CAMPOS[campo] for campo in novos)
            resumo = f"Campos preenchidos: {rotulos}."
        else:
            resumo = "Nenhum campo novo preenchido."
        self.mostrar_status(f"Leitura concluída. {resumo} {faltantes} para preencher.")

    def preencher_campo(self, campo, valor):
        entrada = self.campos[campo]
        inicio = "1.0" if campo == "dispositivo" else 0
        entrada.delete(inicio, "end")
        entrada.insert(inicio, valor)

    def abrir_pasta(self):
        pasta = self.pasta.get()
        if not pasta:
            self.mostrar_status("Escolha a pasta de saída.", erro=True)
            return
        try:
            os.startfile(pasta)
        except OSError:
            self.mostrar_status("Não foi possível abrir a pasta do ofício.", erro=True)

    def gerar(self):
        modelo = self.modelo.get()
        if not modelo:
            self.mostrar_status("Escolha o modelo Word.", erro=True)
            return
        campos = {campo: self.valor_campo(campo).strip() for campo in CAMPOS}
        dados = {
            "numero_oficio": self.numero_oficio.get().strip(),
            "sgd": self.sgd.get().strip(),
            "data": self.data.get().strip(),
        }
        try:
            validar_data(dados["data"])
            if not self.pasta.get():
                self.escolher_pasta()
                if not self.pasta.get():
                    return
            destino = caminho_nomeado(self.pasta.get(), self.nome.get())
            try:
                preencher(modelo, campos, destino, **dados)
            except FileExistsError:
                if not messagebox.askyesno("Gerar ofício", f"Substituir {destino.name}?"):
                    return
                preencher(modelo, campos, destino, sobrescrever=True, **dados)
        except ValueError as erro:
            self.mostrar_status(str(erro), erro=True)
        except (OSError, PackageNotFoundError):
            self.mostrar_status("Confira se o modelo e a pasta estão acessíveis.", erro=True)
        else:
            for chave in self.ultimos_numeros:
                if dados[chave]:
                    self.ultimos_numeros[chave] = dados[chave]
            self.salvar_config()
            self.mostrar_status(f"Ofício salvo em {destino.resolve()}")


def main():
    parser = argparse.ArgumentParser(description=TITULO)
    parser.add_argument("--simulador", action="store_true", help="Aceita processos do simulador local")
    argumentos = parser.parse_args()

    janela = tk.Tk()
    janela.iconbitmap(default=str(ICONE))
    janela.title(f"{TITULO} | MODO SIMULADOR" if argumentos.simulador else TITULO)
    janela.minsize(700, 660)
    janela.option_add("*Font", "TkDefaultFont")
    janela.tk.call("font", "configure", "TkDefaultFont", "-family", "Segoe UI", "-size", 10)
    estilo = ttk.Style(janela)
    estilo.theme_use("clam")
    estilo.configure("Titulo.TLabel", font=("Segoe UI", 17, "bold"))
    estilo.configure("Vazio.TEntry", fieldbackground="#fff4c2")
    estilo.configure("Erro.TLabel", foreground="#a61d2d")
    estilo.configure("Principal.TButton", background="#155a91", foreground="white")
    estilo.map("Principal.TButton", background=[("active", "#104675")])

    Aplicativo(janela, host=HOST if argumentos.simulador else E_PROC_HOST)
    janela.mainloop()


if __name__ == "__main__":
    main()
