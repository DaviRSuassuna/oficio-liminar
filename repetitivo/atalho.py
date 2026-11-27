import os
import subprocess
from pathlib import Path


def localizar_chrome():
    for variavel in ("PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "LOCALAPPDATA"):
        pasta = os.environ.get(variavel)
        if pasta:
            caminho = Path(pasta) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if caminho.is_file():
                return caminho
    return None


def comando_atalho(chrome, perfil):
    def literal(valor):
        return "'" + str(valor).replace("'", "''") + "'"

    argumentos = f'--remote-debugging-port=9222 --user-data-dir="{perfil}"'
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "$desktop = [Environment]::GetFolderPath('DesktopDirectory'); "
        "$shell = New-Object -ComObject WScript.Shell; "
        "$atalho = $shell.CreateShortcut((Join-Path $desktop 'Chrome eproc.lnk')); "
        f"$atalho.TargetPath = {literal(chrome)}; "
        f"$atalho.Arguments = {literal(argumentos)}; "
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
    try:
        subprocess.run(comando_atalho(chrome, perfil), check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as erro:
        raise RuntimeError("Não foi possível criar o atalho Chrome eproc na Área de Trabalho.") from erro


def main():
    try:
        criar_atalho()
    except RuntimeError as erro:
        raise SystemExit(str(erro)) from None
    print("Atalho Chrome eproc criado na Área de Trabalho.")


if __name__ == "__main__":
    main()
