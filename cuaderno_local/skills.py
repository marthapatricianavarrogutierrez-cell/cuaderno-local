"""Skills con divulgación progresiva y validación por hash.

Al arrancar sólo se lee el frontmatter YAML (nombre, descripción, herramienta) de cada SKILL.md.
El cuerpo completo se carga cuando una tarea lo necesita. Cada archivo se compara con su SHA-256
en skills/skills.lock: si alguien modificó una skill sin volver a validarla, no se carga.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import config


class SkillNoValida(RuntimeError):
    pass


@dataclass
class Skill:
    nombre: str
    descripcion: str
    herramienta: str
    ruta: Path
    _cuerpo: str | None = field(default=None, repr=False)

    def cuerpo(self) -> str:
        """Carga el detalle completo sólo cuando se usa (divulgación progresiva)."""
        if self._cuerpo is None:
            texto = self.ruta.read_text(encoding="utf8")
            self._cuerpo = texto.split("---", 2)[2].strip()
        return self._cuerpo


def sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _leer_sello(dir_skills: Path) -> dict[str, str]:
    sello = dir_skills / "skills.lock"
    if not sello.exists():
        raise SkillNoValida("Falta skills/skills.lock (corre scripts/sellar_politica.py).")
    pares = {}
    for linea in sello.read_text(encoding="utf8").splitlines():
        if linea.strip() and not linea.startswith("#"):
            h, nombre = linea.split(maxsplit=1)
            pares[nombre.strip()] = h
    return pares


def descubrir(dir_skills: Path | None = None, verificar: bool = True) -> dict[str, Skill]:
    dir_skills = Path(dir_skills or config.DIR_SKILLS)
    sellos = _leer_sello(dir_skills) if verificar else {}
    encontradas = {}
    for ruta in sorted(dir_skills.glob("*/SKILL.md")):
        relativo = ruta.relative_to(dir_skills).as_posix()
        if verificar and sellos.get(relativo) != sha256(ruta):
            raise SkillNoValida(f"La skill {relativo} cambió y no fue validada de nuevo; no se carga.")
        cabecera = ruta.read_text(encoding="utf8").split("---", 2)[1]
        meta = yaml.safe_load(cabecera)
        encontradas[meta["herramienta"]] = Skill(meta["name"], meta["description"], meta["herramienta"], ruta)
    return encontradas
