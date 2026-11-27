import argparse
import json
import os
import tkinter as tk
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk

from docx.opc.exceptions import PackageNotFoundError

from .eproc import E_PROC_HOST, SEM_ABAS, ler_processo, listar_abas
from .extracao import extrair_campos
from .oficio import CAMPOS, MARCADOR, caminho_oficio, preencher
from .simulador import HOST, abrir_chrome, localizar_chrome, servidor


TITULO = "Ofício de Liminar - SEFAZ"


def campo_vazio(valor):
    return valor.strip() in ("", MARCADOR)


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
        self.pasta_oficio = None
        appdata = os.environ.get("APPDATA")
        self.config = Path(appdata) / "Repetitivo" / "config.json" if appdata else None

        cabecalho = ttk.Frame(self)
        cabecalho.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(cabecalho, text=TITULO, style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(
            cabecalho, text="Abra o processo no Chrome e revise os campos antes de gerar o Word."
        ).pack(anchor="w")

        selecao = ttk.LabelFrame(self, text="1. Modelo e pasta", padding=(10, 6))
        selecao.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        selecao.columnconfigure(1, weight=1)
        self.seletor(selecao, 0, "Modelo Word", self.modelo, self.escolher_modelo)
        self.seletor(selecao, 1, "Pasta de saída", self.pasta, self.escolher_pasta)

        leitura = ttk.LabelFrame(self, text="2. Ler processo", padding=(10, 6))
        leitura.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        leitura.columnconfigure(1, weight=1)
        ttk.Label(leitura, text="Processo aberto no Chrome").grid(
            row=0, column=0, sticky="w", padx=(0, 10)
        )
        self.seletor_abas = ttk.Combobox(leitura, state="readonly")
        self.seletor_abas.grid(row=0, column=1, sticky="ew", pady=2)
        self.botao_atualizar = ttk.Button(
            leitura, text="Atualizar abas", command=self.atualizar_abas
        )
        self.botao_atualizar.grid(row=0, column=2, padx=(6, 0), pady=2)
        self.botao_ler = ttk.Button(leitura, text="Ler processo", command=self.ler)
        self.botao_ler.grid(row=1, column=0, sticky="w", pady=(4, 0))

        revisao = ttk.LabelFrame(self, text="3. Conferir e gerar", padding=(10, 6))
        revisao.grid(row=3, column=0, sticky="nsew")
        revisao.columnconfigure(1, weight=1)
        for linha, (campo, rotulo) in enumerate(CAMPOS.items()):
            ttk.Label(revisao, text=rotulo).grid(
                row=linha, column=0, sticky="nw", padx=(0, 10), pady=2
            )
            if campo == "dispositivo":
                entrada = tk.Text(revisao, height=3, width=35, wrap="word",
                                  font="TkDefaultFont", undo=True)
                revisao.rowconfigure(linha, weight=1)
                entrada.bind("<<Modified>>", self.dispositivo_alterado)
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

        acoes = ttk.Frame(revisao)
        acoes.grid(row=len(CAMPOS), column=0, columnspan=3, sticky="e", pady=(6, 0))
        self.botao_pasta = ttk.Button(acoes, text="Abrir pasta", command=self.abrir_pasta)
        self.botao_pasta.state(["disabled"])
        self.botao_pasta.pack(side="left", padx=(0, 6))
        self.botao_gerar = ttk.Button(
            acoes, text="Gerar ofício", style="Principal.TButton", command=self.gerar
        )
        self.botao_gerar.pack(side="left")

        self.barra_status = ttk.Label(self, textvariable=self.status)
        self.barra_status.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        self.bind("<Configure>", self.ajustar_status)
        self.carregar_config()
        janela.protocol("WM_DELETE_WINDOW", self.fechar)
        self.atualizar_abas()

    def ajustar_status(self, evento):
        self.barra_status.configure(wraplength=max(1, evento.width - 32))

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

    def fechar(self):
        if self.config is not None:
            try:
                self.config.parent.mkdir(parents=True, exist_ok=True)
                dados = {"modelo": self.modelo.get(), "pasta": self.pasta.get()}
                self.config.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
            except OSError:
                messagebox.showwarning("Configuração", "Não foi possível salvar o modelo e a pasta.")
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

    def escolher_modelo(self):
        caminho = filedialog.askopenfilename(filetypes=[("Modelo Word", "*.docx")])
        if caminho:
            self.modelo.set(caminho)

    def escolher_pasta(self):
        caminho = filedialog.askdirectory()
        if caminho:
            self.pasta.set(caminho)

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
        self.mostrar_status("Buscando abas do processo...")
        self.iniciar_busca(listar_abas, lambda resultado: self.exibir_abas(
            resultado, aba_anterior, ler_depois
        ))

    def exibir_abas(self, resultado, aba_anterior, ler_depois):
        self.ocupar_leitura(False)
        self.abas = [] if isinstance(resultado, str) else resultado
        self.seletor_abas.set("")
        self.seletor_abas.configure(values=[
            f"{aba.numero or 'Número indisponível'} - {aba.titulo[:55]}"
            for aba in self.abas
        ])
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
            if ler_depois:
                self.ler()
            else:
                self.mostrar_status("Pronto")

    def ler(self):
        if not self.abas:
            self.atualizar_abas(ler_depois=True)
            return
        aba = self.abas[self.seletor_abas.current()].id
        self.ocupar_leitura(True)
        self.botao_gerar.state(["disabled"])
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
        if isinstance(resultado, str):
            self.mostrar_status(resultado, erro=True)
            return

        for campo, entrada in self.campos.items():
            valor = resultado[campo] or ""
            inicio = "1.0" if campo == "dispositivo" else 0
            entrada.delete(inicio, "end")
            entrada.insert(inicio, valor)
        faltantes = sum(campo_vazio(valor or "") for valor in resultado.values())
        encontrados = len(CAMPOS) - faltantes
        self.mostrar_status(f"Leitura concluída: {encontrados} campos encontrados, {faltantes} para preencher")

    def abrir_pasta(self):
        try:
            os.startfile(self.pasta_oficio)
        except OSError:
            self.mostrar_status("Não foi possível abrir a pasta do ofício.", erro=True)

    def gerar(self):
        modelo, pasta = self.modelo.get(), self.pasta.get()
        if not modelo or not pasta:
            self.mostrar_status("Escolha o modelo Word e a pasta de saída.", erro=True)
            return
        campos = {campo: self.valor_campo(campo).strip() for campo in CAMPOS}
        try:
            destino = caminho_oficio(pasta, campos["autos"])
            try:
                preencher(modelo, campos, destino)
            except FileExistsError:
                if not messagebox.askyesno("Gerar ofício", f"Substituir {destino.name}?"):
                    return
                preencher(modelo, campos, destino, sobrescrever=True)
        except ValueError as erro:
            self.mostrar_status(str(erro), erro=True)
        except (OSError, PackageNotFoundError):
            self.mostrar_status("Confira se o modelo e a pasta estão acessíveis.", erro=True)
        else:
            self.pasta_oficio = destino.resolve().parent
            self.botao_pasta.state(["!disabled"])
            self.mostrar_status(f"Ofício salvo em {destino.resolve()}")


def main():
    parser = argparse.ArgumentParser(description=TITULO)
    parser.add_argument("--simulador", action="store_true", help="Abre dois processos fictícios no Chrome")
    argumentos = parser.parse_args()

    janela = tk.Tk()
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

    if not argumentos.simulador:
        Aplicativo(janela)
        janela.mainloop()
        return

    janela.withdraw()
    chrome = localizar_chrome()
    try:
        if chrome is None:
            raise RuntimeError("Google Chrome não foi encontrado nos caminhos padrão do Windows.")
        with servidor() as url, abrir_chrome(chrome, url):
            Aplicativo(janela, host=HOST)
            janela.deiconify()
            janela.mainloop()
    except (OSError, RuntimeError) as erro:
        messagebox.showerror("Modo simulador", str(erro), parent=janela)
        janela.destroy()


if __name__ == "__main__":
    main()
