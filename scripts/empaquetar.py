"""Arma el paquete de entrega: SHA256SUMS.txt + dist/cuaderno-local-v<version>.zip (+ su .sha256).

Excluye lo que NO se distribuye: modelos, .env, logs, salidas, entornos y cachés.

    python scripts/empaquetar.py
"""
from __future__ import annotations

import fnmatch
import hashlib
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VERSION = "1.0.0"
EXCLUIR_CARPETAS = {".venv", "modelos", "logs", "salidas", "dist", "__pycache__", ".git"}
EXCLUIR_ARCHIVOS = [".env", "*.env", "*.pyc", "*.bin", "*.safetensors", "SHA256SUMS.txt"]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def archivos() -> list[Path]:
    salida = []
    for p in sorted(RAIZ.rglob("*")):
        rel = p.relative_to(RAIZ)
        if not p.is_file() or set(rel.parts) & EXCLUIR_CARPETAS:
            continue
        if any(fnmatch.fnmatch(p.name, pat) for pat in EXCLUIR_ARCHIVOS) and p.name != "env_example":
            continue
        salida.append(p)
    return salida


def main() -> int:
    lista = archivos()
    sumas = "".join(f"{sha256(p)}  {p.relative_to(RAIZ).as_posix()}\n" for p in lista)
    (RAIZ / "SHA256SUMS.txt").write_bytes(sumas.encode("utf8"))
    (RAIZ / "dist").mkdir(exist_ok=True)
    zip_ruta = RAIZ / "dist" / f"cuaderno-local-v{VERSION}.zip"
    with zipfile.ZipFile(zip_ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for p in lista + [RAIZ / "SHA256SUMS.txt"]:
            z.write(p, f"cuaderno-local/{p.relative_to(RAIZ).as_posix()}")
    huella = sha256(zip_ruta)
    (zip_ruta.with_suffix(".zip.sha256")).write_text(f"{huella}  {zip_ruta.name}\n", encoding="utf8")
    print(f"{len(lista)} archivos · SHA256SUMS.txt · {zip_ruta.relative_to(RAIZ)} ({zip_ruta.stat().st_size / 1024:.0f} KB)")
    print(f"SHA-256 del zip: {huella}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
