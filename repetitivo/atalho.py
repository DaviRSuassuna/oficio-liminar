import os
import subprocess
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[1]
ICONE = RAIZ / "repetitivo" / "recursos" / "icone.ico"


def localizar_chrome():
    for variavel in ("PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "LOCALAPPDATA"):
        pasta = os.environ.get(variavel)
        if pasta:
            caminho = Path(pasta) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if caminho.is_file():
                return caminho
    return None


def comando_atalho(chrome, perfil):
    argumentos = f'--remote-debugging-port=9222 --user-data-dir="{perfil}"'
    return comando_windows("Chrome eproc", chrome, argumentos)


def comando_atalho_programa(raiz=RAIZ):
    pythonw = raiz / ".venv" / "Scripts" / "pythonw.exe"
    icone = raiz / "repetitivo" / "recursos" / "icone.ico"
    return comando_windows("Ofício Liminar", pythonw, "-m repetitivo.app", raiz, icone)


def comando_windows(nome, executavel, argumentos, pasta=None, icone=None):
    def literal(valor):
        return "'" + str(valor).replace("'", "''") + "'"

    propriedades = ""
    if pasta is not None:
        propriedades += f"$atalho.WorkingDirectory = {literal(pasta)}; "
    if icone is not None:
        propriedades += f"$atalho.IconLocation = {literal(f'{icone},0')}; "
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "$desktop = [Environment]::GetFolderPath('DesktopDirectory'); "
        "$shell = New-Object -ComObject WScript.Shell; "
        f"$atalho = $shell.CreateShortcut((Join-Path $desktop {literal(nome + '.lnk')})); "
        f"$atalho.TargetPath = {literal(executavel)}; "
        f"$atalho.Arguments = {literal(argumentos)}; "
        f"{propriedades}"
        "$atalho.Save()"
    )
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]


def criar_atalho():
    chrome = localizar_chrome()
    if chrome is None:
        raise RuntimeError("Google Chrome não foi encontrado nos caminhos padrão do Windows.")
    localappdata = os.environ.get("LOCALAPPDATA")
    if not localappdata:
        raise RuntimeError("A pasta LOCALAPPDATA do Windows não foi encontrada.")
    perfil = Path(localappdata) / "Repetitivo" / "chrome-eproc"
    executar_comando(comando_atalho(chrome, perfil), "Chrome eproc")


def criar_atalho_programa():
    if not (RAIZ / ".venv" / "Scripts" / "pythonw.exe").is_file():
        raise RuntimeError("O pythonw.exe do ambiente .venv não foi encontrado.")
    executar_comando(comando_atalho_programa(), "Ofício Liminar")


def executar_comando(comando, nome):
    try:
        subprocess.run(comando, check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.CalledProcessError) as erro:
        raise RuntimeError(f"Não foi possível criar o atalho {nome} na Área de Trabalho.") from erro


def main():
    try:
        criar_atalho()
    except RuntimeError as erro:
        raise SystemExit(str(erro)) from None
    print("Atalho Chrome eproc criado na Área de Trabalho.")


if __name__ == "__main__":
    main()
