"""Abre el ejecutable local de EvaDestroyer en esta cuenta de Windows."""

import subprocess
import sys
from pathlib import Path
from tkinter import messagebox


if __name__ == "__main__":
    app = Path(__file__).resolve().parent / "dist" / "EvaDestroyer" / "EvaDestroyer.exe"
    try:
        subprocess.Popen([app, *sys.argv[1:]])
    except OSError:
        messagebox.showerror("EvaDestroyer", "Compila primero el ejecutable con crear_instalador.ps1.")
