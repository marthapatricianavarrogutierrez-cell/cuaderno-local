"""Carga la política y verifica que la parte BLOQUEADA no se haya alterado (sello SHA-256)."""
from __future__ import annotations

import hashlib
import ipaddress
import json
from dataclasses import dataclass

import yaml

from . import config


class PoliticaInvalida(RuntimeError):
    pass


def huella(bloqueadas: dict) -> str:
    canon = json.dumps(bloqueadas, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf8")).hexdigest()


@dataclass(frozen=True)
class Politica:
    bloqueadas: dict
    configurables: dict

    def get(self, clave: str):
        if clave in self.bloqueadas:
            return self.bloqueadas[clave]
        return self.configurables[clave]


def _validar(b: dict, c: dict) -> None:
    host = b["panel_host"]
    if host in ("0.0.0.0", "::") or not ipaddress.ip_address(host).is_loopback:
        raise PoliticaInvalida(f"panel_host={host!r}: el panel sólo puede escuchar en la propia máquina.")
    if b["modo_red"] not in ("sin_salida", "solo_localhost"):
        raise PoliticaInvalida(f"modo_red desconocido: {b['modo_red']!r}")
    if c["dispositivo"] not in b["dispositivos_permitidos"]:
        raise PoliticaInvalida(f"dispositivo {c['dispositivo']!r} no está en {b['dispositivos_permitidos']}")
    for h in b["requiere_aprobacion"]:
        if h not in b["herramientas_permitidas"]:
            raise PoliticaInvalida(f"{h} requiere aprobación pero no está permitida")
    if not 1 <= int(c["paginas_max"]) <= 20:
        raise PoliticaInvalida("paginas_max fuera de rango (1-20)")


def cargar(verificar_sello: bool = True) -> Politica:
    datos = yaml.safe_load(config.ARCHIVO_POLITICA.read_text(encoding="utf8"))
    b, c = datos["bloqueadas"], datos["configurables"]
    if verificar_sello:
        if not config.ARCHIVO_SELLO.exists():
            raise PoliticaInvalida("Falta politica/politica.lock (corre scripts/sellar_politica.py como administrador).")
        esperado = config.ARCHIVO_SELLO.read_text(encoding="utf8").split()[0]
        if huella(b) != esperado:
            raise PoliticaInvalida("La sección BLOQUEADA de la política cambió y no fue sellada de nuevo. El agente no arranca.")
    _validar(b, c)
    return Politica(b, c)
