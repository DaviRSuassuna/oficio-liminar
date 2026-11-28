import os
import subprocess
import sys
from urllib.error import URLError
from urllib.request import urlopen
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


def argumentos_chrome(perfil):
    return ["--remote-debugging-port=9222", f"--user-data-dir={perfil}"]


def comando_abrir_chrome(chrome, perfil):
    return [str(chrome), *argumentos_chrome(perfil)]


def comando_atalho(chrome, perfil):
    porta, perfil_arg = argumentos_chrome(perfil)
    prefixo, caminho = perfil_arg.split("=", 1)
    return comando_windows("Chrome eproc", chrome, f'{porta} {prefixo}="{caminho}"')


def comando_atalho_programa(raiz=RAIZ, *, menu_iniciar=False):
    if getattr(sys, "frozen", False):
        executavel = Path(sys.executable)
        pasta, argumentos, icone = executavel.parent, "", executavel
    else:
        executavel = raiz / ".venv" / "Scripts" / "pythonw.exe"
        pasta, argumentos = raiz, "-m repetitivo.app"
        icone = raiz / "repetitivo" / "recursos" / "icone.ico"
    return comando_windows("Ofício Liminar", executavel, argumentos, pasta, icone,
                           menu_iniciar=menu_iniciar)


def comando_windows(nome, executavel, argumentos, pasta=None, icone=None, *, menu_iniciar=False):
    def literal(valor):
        return "'" + str(valor).replace("'", "''") + "'"

    propriedades = ""
    if pasta is not None:
        propriedades += f"$atalho.WorkingDirectory = {literal(pasta)}; "
    if icone is not None:
        propriedades += f"$atalho.IconLocation = {literal(f'{icone},0')}; "
    destino = r"Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'" if menu_iniciar else (
        "[Environment]::GetFolderPath('DesktopDirectory')"
    )
    script = (
        "$ErrorActionPreference = 'Stop'; "
        f"$destino = {destino}; "
        "$shell = New-Object -ComObject WScript.Shell; "
        f"$atalho = $shell.CreateShortcut((Join-Path $destino {literal(nome + '.lnk')})); "
        f"$atalho.TargetPath = {literal(executavel)}; "
        f"$atalho.Arguments = {literal(argumentos)}; "
        f"{propriedades}"
        "$atalho.Save()"
    )
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]


def chrome_e_perfil():
    chrome = localizar_chrome()
    if chrome is None:
        raise RuntimeError("Google Chrome não foi encontrado nos caminhos padrão do Windows.")
    localappdata = os.environ.get("LOCALAPPDATA")
    if not localappdata:
        raise RuntimeError("A pasta LOCALAPPDATA do Windows não foi encontrada.")
    perfil = Path(localappdata) / "Repetitivo" / "chrome-eproc"
    return chrome, perfil


def abrir_chrome():
    try:
        with urlopen("http://127.0.0.1:9222/json/version", timeout=1):
            return "O Chrome eproc já está aberto."
    except (URLError, TimeoutError):
        subprocess.Popen(comando_abrir_chrome(*chrome_e_perfil()))
    return "Chrome eproc aberto. Abra o processo e clique em Atualizar."


def criar_atalho():
    executar_comando(comando_atalho(*chrome_e_perfil()), "Chrome eproc")


def criar_atalho_programa():
    if not getattr(sys, "frozen", False) and not (RAIZ / ".venv" / "Scripts" / "pythonw.exe").is_file():
        raise RuntimeError("O pythonw.exe do ambiente .venv não foi encontrado.")
    executar_comando(comando_atalho_programa(), "Ofício Liminar")
    executar_comando(comando_atalho_programa(menu_iniciar=True), "Ofício Liminar")


def executar_comando(comando, nome):
    try:
        subprocess.run(comando, check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.CalledProcessError) as erro:
        raise RuntimeError(f"Não foi possível criar o atalho {nome}.") from erro


def main():
    try:
        criar_atalho()
    except RuntimeError as erro:
        raise SystemExit(str(erro)) from None
    print("Atalho Chrome eproc criado na Área de Trabalho.")


if __name__ == "__main__":
    main()
