"""Entrada segura: valida el PDF y lo convierte en imágenes de página (PyMuPDF, sin red)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

TAMANO_MAXIMO = 15 * 1024 * 1024


class EntradaInvalida(ValueError):
    pass


def ruta_segura(ruta: str | Path, carpeta_permitida: Path) -> Path:
    from . import config

    p = Path(ruta)
    if not p.is_absolute():  # acepta "datos/tareas/x.pdf" (desde la raíz) o sólo "x.pdf"
        candidatos = [config.RAIZ / p, carpeta_permitida / p]
        p = next((c for c in candidatos if c.exists()), candidatos[0])
    p = p.resolve()
    base = carpeta_permitida.resolve()
    if base not in p.parents:
        raise EntradaInvalida(f"Sólo se aceptan archivos dentro de {base.name}/.")
    if p.suffix.lower() != ".pdf":
        raise EntradaInvalida("El archivo debe ser un PDF.")
    if not p.exists():
        raise EntradaInvalida(f"No existe el archivo {p.name}.")
    if p.stat().st_size > TAMANO_MAXIMO:
        raise EntradaInvalida("El PDF pasa de 15 MB.")
    with open(p, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise EntradaInvalida("El archivo no es un PDF válido (no tiene encabezado %PDF).")
    return p


def paginas(ruta: Path, lado_max: int = 1024, maximo: int = 6, seleccion: list[int] | None = None) -> list[Image.Image]:
    """Convierte las páginas a imágenes. `seleccion` son números de página (1, 2, …) o None para todas."""
    import pymupdf as fitz

    imagenes = []
    with fitz.open(ruta) as doc:
        if doc.page_count == 0:
            raise EntradaInvalida("El PDF no tiene páginas.")
        numeros = seleccion or list(range(1, doc.page_count + 1))
        if any(not 1 <= n <= doc.page_count for n in numeros):
            raise EntradaInvalida(f"El PDF tiene {doc.page_count} páginas; revisa --paginas.")
        for n in numeros[:maximo]:
            pagina = doc[n - 1]
            escala = lado_max / max(pagina.rect.width, pagina.rect.height)
            pix = pagina.get_pixmap(matrix=fitz.Matrix(escala, escala), alpha=False)
            imagenes.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
    return imagenes
