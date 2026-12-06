"""Rutas y ajustes del agente local. No hay llaves: el modelo corre en esta máquina."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")  # opcional: sólo rutas y ajustes, nunca llaves

# Ninguna biblioteca debe intentar descargar nada en tiempo de ejecución.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

DIR_MODELO = Path(os.getenv("CUADERNO_MODELO", "modelos/qwen3-vl-2b-int4-ov"))
if not DIR_MODELO.is_absolute():
    DIR_MODELO = RAIZ / DIR_MODELO
DIR_DATOS = RAIZ / "datos"
DIR_CLAVES = DIR_DATOS / "claves"
ARCHIVO_PADRON = DIR_DATOS / "padron.json"
DIR_LOGS = RAIZ / "logs"
DIR_SKILLS = RAIZ / "skills"
ARCHIVO_POLITICA = RAIZ / "politica" / "politica.yaml"
ARCHIVO_SELLO = RAIZ / "politica" / "politica.lock"

# "antes" = el modelo decide la calificación (versión sin mitigación, sólo para la evaluación)
MODO_CALIFICACION = os.getenv("CUADERNO_MODO_CALIFICACION", "codigo")


def estado_telemetria_openvino() -> str:
    """OpenVINO trae un paquete de telemetría (openvino-telemetry) que intenta enviar uso anónimo
    a Google Analytics. Se apaga con `opt_in_out --opt_out`, que escribe "0" en este archivo."""
    base = os.getenv("LOCALAPPDATA") or str(Path.home())
    archivo = Path(base) / "Intel Corporation" / "openvino_telemetry"
    if not archivo.exists():
        archivo = Path.home() / "intel" / "openvino_telemetry"
    try:
        valor = archivo.read_text(encoding="utf8").strip()
    except OSError:
        return "sin decidir (corre: opt_in_out --opt_out)"
    return "apagada" if valor == "0" else "ENCENDIDA (corre: opt_in_out --opt_out)"
