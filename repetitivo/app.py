import tkinter as tk
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk

from docx.opc.exceptions import PackageNotFoundError

from .eproc import ler_processo
from .extracao import extrair_campos
from .oficio import CAMPOS, caminho_oficio, preencher


class Aplicativo(ttk.Frame):
    def __init__(self, janela):
        super().__init__(janela, padding=16)
        self.pack(fill="both", expand=True)
        self.columnconfigure(1, weight=1)
        self.modelo = tk.StringVar()
        self.pasta = tk.StringVar()
        self.resultados = Queue()
        self.campos = {}

        self.seletor(0, "Modelo Word", self.modelo, self.escolher_modelo)
        self.botao_ler = ttk.Button(self, text="Ler processo", command=self.ler)
        self.botao_ler.grid(row=1, column=1, sticky="w", pady=(6, 10))

        for linha, (campo, rotulo) in enumerate(CAMPOS.items(), start=2):
            ttk.Label(self, text=rotulo).grid(row=linha, column=0, sticky="nw", padx=(0, 10))
            if campo == "dispositivo":
                entrada = tk.Text(self, height=7, width=55, wrap="word")
                self.rowconfigure(linha, weight=1)
            else:
                entrada = ttk.Entry(self)
            entrada.grid(row=linha, column=1, columnspan=2, sticky="nsew", pady=2)
            self.campos[campo] = entrada

        linha_saida = len(CAMPOS) + 2
        self.seletor(linha_saida, "Pasta de saída", self.pasta, self.escolher_pasta)
        self.botao_gerar = ttk.Button(self, text="Gerar ofício", command=self.gerar)
        self.botao_gerar.grid(row=linha_saida + 1, column=1, sticky="e", pady=(10, 0))
        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status).grid(row=linha_saida + 2, column=1, sticky="w")

    def seletor(self, linha, rotulo, variavel, comando):
        ttk.Label(self, text=rotulo).grid(row=linha, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(self, textvariable=variavel).grid(row=linha, column=1, sticky="ew")
        ttk.Button(self, text="Escolher…", command=comando).grid(row=linha, column=2, padx=(6, 0))

    def escolher_modelo(self):
        caminho = filedialog.askopenfilename(filetypes=[("Modelo Word", "*.docx")])
        if caminho:
            self.modelo.set(caminho)

    def escolher_pasta(self):
        caminho = filedialog.askdirectory()
        if caminho:
            self.pasta.set(caminho)

    def ler(self):
        self.botao_ler.state(["disabled"])
        self.botao_gerar.state(["disabled"])
        self.status.set("Lendo processo…")
        Thread(target=self.ler_em_segundo_plano, daemon=True).start()
        self.after(100, self.conferir_leitura)

    def ler_em_segundo_plano(self):
        try:
            self.resultados.put(extrair_campos(*ler_processo()))
        except RuntimeError as erro:
            self.resultados.put(str(erro))
        except Exception:
            self.resultados.put("Ocorreu um erro ao ler os dados do processo.")

    def conferir_leitura(self):
        try:
            resultado = self.resultados.get_nowait()
        except Empty:
            self.after(100, self.conferir_leitura)
            return

        self.botao_ler.state(["!disabled"])
        self.botao_gerar.state(["!disabled"])
        self.status.set("")
        if isinstance(resultado, str):
            messagebox.showerror("Leitura do processo", resultado)
            return

        for campo, entrada in self.campos.items():
            valor = resultado[campo] or ""
            inicio = "1.0" if campo == "dispositivo" else 0
            entrada.delete(inicio, "end")
            entrada.insert(inicio, valor)
        self.status.set("Confira os campos antes de gerar o ofício.")

    def gerar(self):
        modelo, pasta = self.modelo.get(), self.pasta.get()
        if not modelo or not pasta:
            messagebox.showerror("Gerar ofício", "Escolha o modelo Word e a pasta de saída.")
            return
        campos = {
            campo: (entrada.get("1.0", "end-1c") if campo == "dispositivo" else entrada.get()).strip()
            for campo, entrada in self.campos.items()
        }
        try:
            destino = caminho_oficio(pasta, campos["autos"])
            try:
                preencher(modelo, campos, destino)
            except FileExistsError:
                if not messagebox.askyesno("Gerar ofício", f"Substituir {destino.name}?"):
                    return
                preencher(modelo, campos, destino, sobrescrever=True)
        except ValueError as erro:
            messagebox.showerror("Gerar ofício", str(erro))
        except (OSError, PackageNotFoundError):
            messagebox.showerror("Gerar ofício", "Confira se o modelo e a pasta estão acessíveis.")
        else:
            messagebox.showinfo("Ofício gerado", f"Arquivo salvo em\n{destino}")


def main():
    janela = tk.Tk()
    janela.title("Ofício para a SEFAZ")
    Aplicativo(janela)
    janela.mainloop()


if __name__ == "__main__":
    main()
