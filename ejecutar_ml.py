"""Ejecuta los notebooks en su directorio y guarda salidas de análisis localmente."""

import argparse
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient


def main():
    os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    cli = argparse.ArgumentParser()
    cli.add_argument("--desde", type=int, default=1)
    cli.add_argument("--hasta", type=int, default=8)
    args = cli.parse_args()
    raiz = Path(__file__).resolve().parent
    salida = raiz / "artifacts" / "notebooks_ejecutados"
    salida.mkdir(parents=True, exist_ok=True)
    for ruta in sorted((raiz / "notebooks").glob("*.ipynb")):
        if not args.desde <= int(ruta.name[:2]) <= args.hasta:
            continue
        print(ruta.name, flush=True)
        nb = nbformat.read(ruta, as_version=4)
        NotebookClient(nb, timeout=3600, kernel_name="python3").execute(cwd=str(ruta.parent))
        nbformat.write(nb, salida / ruta.name)


if __name__ == "__main__":
    main()
