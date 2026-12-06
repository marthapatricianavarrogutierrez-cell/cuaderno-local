"""(Administrador) Sella la sección bloqueada de la política y valida las skills con SHA-256.

    python scripts/sellar_politica.py

Escribe politica/politica.lock y skills/skills.lock. El agente compara esos sellos al arrancar.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml  # noqa: E402

from cuaderno_local import config  # noqa: E402
from cuaderno_local.politica import huella  # noqa: E402
from cuaderno_local.skills import sha256  # noqa: E402

datos = yaml.safe_load(config.ARCHIVO_POLITICA.read_text(encoding="utf8"))
h = huella(datos["bloqueadas"])
config.ARCHIVO_SELLO.write_text(f"{h}  bloqueadas\n", encoding="utf8")
print(f"politica.lock  {h[:16]}…")

lineas = ["# SHA-256 de cada skill validada. Si un SKILL.md cambia, el agente no lo carga."]
for ruta in sorted(config.DIR_SKILLS.glob("*/SKILL.md")):
    rel = ruta.relative_to(config.DIR_SKILLS).as_posix()
    lineas.append(f"{sha256(ruta)}  {rel}")
    print(f"skills.lock    {lineas[-1][:16]}…  {rel}")
(config.DIR_SKILLS / "skills.lock").write_text("\n".join(lineas) + "\n", encoding="utf8")
