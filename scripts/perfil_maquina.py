"""Perfil de la máquina: CPU, GPU, NPU, RAM y dispositivos que ve OpenVINO.

    python scripts/perfil_maquina.py            # imprime y guarda docs/perfil_maquina.json
"""
from __future__ import annotations

import json
import platform
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def ps(comando: str) -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-Command", comando], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip()


def main() -> None:
    perfil = {"sistema": f"{platform.system()} {platform.release()} ({platform.version()})", "python": platform.python_version()}
    if platform.system() == "Windows":
        perfil["cpu"] = ps("(Get-CimInstance Win32_Processor | Select-Object -First 1).Name")
        perfil["nucleos"] = ps("(Get-CimInstance Win32_Processor | Select-Object -First 1).NumberOfCores")
        perfil["hilos"] = ps("(Get-CimInstance Win32_Processor | Select-Object -First 1).NumberOfLogicalProcessors")
        perfil["gpu"] = ps("(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join '; '")
        perfil["ram_gb"] = round(float(ps("(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory")) / 2**30, 1)
        npu = ps("Get-PnpDevice -PresentOnly | Where-Object { $_.FriendlyName -cmatch '\bNPU\b|AI Boost|Neural Processing' } | Select-Object -ExpandProperty FriendlyName")
        perfil["npu"] = npu or "no detectada"
    try:
        import openvino as ov

        core = ov.Core()
        perfil["openvino"] = ov.__version__.split("-")[0]
        perfil["dispositivos_openvino"] = {d: core.get_property(d, "FULL_DEVICE_NAME") for d in core.available_devices}
    except Exception as e:  # noqa: BLE001
        perfil["openvino"] = f"no disponible ({e})"
    ancho = max(len(k) for k in perfil)
    for k, v in perfil.items():
        print(f"{k:<{ancho}} : {v}")
    salida = RAIZ / "docs" / "perfil_maquina.json"
    salida.parent.mkdir(exist_ok=True)
    salida.write_text(json.dumps(perfil, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"\nGuardado en docs/{salida.name}")


if __name__ == "__main__":
    sys.exit(main())
