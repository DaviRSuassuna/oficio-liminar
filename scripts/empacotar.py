import os
from pathlib import Path
import subprocess
import sys


RAIZ = Path(__file__).resolve().parents[1]
NOME = "Oficio Liminar"


def main():
    import playwright

    driver = Path(playwright.__file__).with_name("driver")
    comando = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
        "--name", NOME, "--icon", str(RAIZ / "repetitivo/recursos/icone.ico"),
        "--specpath", "build", "--paths", str(RAIZ),
        "--hidden-import", "repetitivo.app",
        "--add-data", f"{RAIZ / 'repetitivo/interface'}{os.pathsep}repetitivo/interface",
        "--add-data", f"{RAIZ / 'repetitivo/recursos'}{os.pathsep}repetitivo/recursos",
        "--add-data", f"{driver}{os.pathsep}playwright/driver",
        "build/iniciar_oficio.py",
    ]
    build = RAIZ / "build"
    build.mkdir(exist_ok=True)
    (build / "iniciar_oficio.py").write_text(
        "from repetitivo.app import main\n\nmain()\n", encoding="utf-8"
    )
    subprocess.run(comando, cwd=RAIZ, check=True)
    print(RAIZ / "dist" / f"{NOME}{'.exe' if os.name == 'nt' else ''}")


if __name__ == "__main__":
    main()
