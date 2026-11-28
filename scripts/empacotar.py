from pathlib import Path
import shutil
import subprocess
import sys


RAIZ = Path(__file__).resolve().parents[1]
NOME = "Oficio Liminar"


def main():
    import playwright

    driver = Path(playwright.__file__).with_name("driver")
    comando = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed",
        "--name", NOME, "--icon", str(RAIZ / "repetitivo/recursos/icone.ico"),
        "--specpath", "build", "--paths", str(RAIZ),
        "--hidden-import", "repetitivo.app",
        "--add-data", f"{RAIZ / 'repetitivo/interface'};repetitivo/interface",
        "--add-data", f"{RAIZ / 'repetitivo/recursos'};repetitivo/recursos",
        "--add-data", f"{driver};playwright/driver",
        "build/iniciar_oficio.py",
    ]
    build = RAIZ / "build"
    build.mkdir(exist_ok=True)
    (build / "iniciar_oficio.py").write_text(
        "from repetitivo.app import main\n\nmain()\n", encoding="utf-8"
    )
    subprocess.run(comando, cwd=RAIZ, check=True)
    dist = RAIZ / "dist"
    zip_path = shutil.make_archive(str(dist / NOME), "zip", root_dir=dist, base_dir=NOME)
    print(zip_path)


if __name__ == "__main__":
    main()
