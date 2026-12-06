"""Log de auditoría estructurado (JSON Lines): un evento por línea, sin nombres de estudiantes."""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

from . import config

ZONA = timezone(timedelta(hours=-6))  # Ciudad de México


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def id_estudiante(nombre: str) -> str:
    """Identificador estable y no reversible a simple vista (para no escribir nombres en el log)."""
    return "est-" + hashlib.sha256(nombre.strip().lower().encode("utf8")).hexdigest()[:8]


class Auditor:
    def __init__(self, carpeta: Path | None = None, sesion: str | None = None):
        self.carpeta = Path(carpeta or config.DIR_LOGS)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.sesion = sesion or uuid.uuid4().hex[:8]
        self.ruta = self.carpeta / f"auditoria-{datetime.now(ZONA):%Y%m%d}.jsonl"

    def evento(self, tipo: str, **datos) -> dict:
        registro = {"ts": datetime.now(ZONA).isoformat(timespec="seconds"), "sesion": self.sesion, "evento": tipo, **datos}
        with open(self.ruta, "a", encoding="utf8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        return registro

    def cronometro(self):
        return _Cronometro()


class _Cronometro:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.segundos = round(time.perf_counter() - self.t0, 2)
        return False
