"""Genera el SBOM (inventario de activos del agente) en formato CycloneDX 1.5 JSON.

Incluye: los paquetes de Python instalados en el entorno de ejecución, el modelo (con la huella
SHA-256 de sus archivos .xml/.bin, si está descargado), las skills y la política.

    python scripts/generar_sbom.py        # escribe sbom.cdx.json
"""
from __future__ import annotations

import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from cuaderno_local import config  # noqa: E402


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def paquetes() -> list[dict]:
    vistos, comps = set(), []
    for d in sorted(metadata.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
        nombre = d.metadata["Name"]
        if not nombre or nombre.lower() in vistos or nombre.lower() in ("pip", "setuptools"):
            continue
        vistos.add(nombre.lower())
        lic = d.metadata.get("License-Expression") or d.metadata.get("License") or ""
        comp = {"type": "library", "name": nombre, "version": d.version,
                "purl": f"pkg:pypi/{nombre.lower()}@{d.version}"}
        if lic and len(lic) < 80:
            comp["licenses"] = [{"license": {"name": lic.strip()}}]
        comps.append(comp)
    return comps


def modelo() -> list[dict]:
    d = config.DIR_MODELO
    comp = {"type": "machine-learning-model", "name": "Qwen3-VL-2B-Instruct (INT4, OpenVINO IR)", "version": "int4-asym-g128",
            "supplier": {"name": "Qwen (Alibaba Cloud)"}, "licenses": [{"license": {"id": "Apache-2.0"}}],
            "externalReferences": [{"type": "website", "url": "https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct"}],
            "properties": [{"name": "cuaderno:distribucion", "value": "NO se incluye en el repositorio; se descarga y convierte (README paso 3)"}]}
    if d.exists():
        comp["hashes"] = []
        comp["properties"] += [{"name": f"sha256:{p.name}", "value": sha256(p)} for p in sorted(d.glob("*.bin")) + sorted(d.glob("*.xml"))]
        tam = sum(p.stat().st_size for p in d.glob("*") if p.is_file())
        comp["properties"].append({"name": "cuaderno:tamano_mb", "value": str(round(tam / 2**20))})
    return [comp]


def archivos_propios() -> list[dict]:
    comps = []
    for p in sorted(list((RAIZ / "skills").glob("*/SKILL.md")) + [RAIZ / "politica" / "politica.yaml"]):
        comps.append({"type": "file", "name": p.relative_to(RAIZ).as_posix(),
                      "hashes": [{"alg": "SHA-256", "content": sha256(p)}]})
    return comps


def main() -> None:
    sbom = {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": f"urn:uuid:{uuid.uuid4()}", "version": 1,
        "metadata": {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "component": {"type": "application", "name": "cuaderno-local", "version": "1.0.0"}},
        "components": paquetes() + modelo() + archivos_propios(),
    }
    salida = RAIZ / "sbom.cdx.json"
    salida.write_text(json.dumps(sbom, ensure_ascii=False, indent=2), encoding="utf8")
    tipos = {}
    for c in sbom["components"]:
        tipos[c["type"]] = tipos.get(c["type"], 0) + 1
    print(f"SBOM CycloneDX 1.5 -> {salida.name}: {len(sbom['components'])} componentes {tipos}")


if __name__ == "__main__":
    main()
