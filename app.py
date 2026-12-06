"""Cuaderno local · califica una tarea manuscrita con un modelo que corre en esta máquina.

Uso:
    python app.py datos/tareas/tarea_yuridia.pdf --tarea U1-T1 --estudiante "Yuridia Valderrama Muñoz"
"""
from __future__ import annotations

import argparse
import sys
import time

from cuaderno_local import config, guardia_red, politica, skills
from cuaderno_local.agente import AgenteCuaderno, Resultado
from cuaderno_local.auditoria import Auditor

AZUL, VERDE, ROJO, GRIS, FIN = "\033[94m", "\033[92m", "\033[91m", "\033[90m", "\033[0m"


def aprobar_en_terminal(res: Resultado) -> bool:
    print(f"\n{AZUL}Propuesta para {res.estudiante} · {res.tarea_id} · identidad {res.identidad}{FIN}")
    for e in res.ejercicios:
        if e.estado == "NO INCLUIDO":
            continue
        color = VERDE if e.estado == "COINCIDE" else ROJO
        print(f"  Ej. {e.id:>2}: {color}{e.estado:<9}{FIN} {e.puntos:>4}/{e.maximo:<3} leído: {str(e.leida)[:40]!r} {GRIS}{e.nota}{FIN}")
    print(f"  {AZUL}Total propuesto: {res.total}/{res.maximo}{FIN}  (los ejercicios en REVISAR los decides tú)")
    print(f"\n{GRIS}Retroalimentación:{FIN} {res.retroalimentacion}\n")
    r = input(f"{ROJO}¿Apruebas registrar esta propuesta? (s/n): {FIN}").strip().lower()
    if not sys.stdin.isatty():
        print(r)
    return r in {"s", "si", "sí"}


def main() -> int:
    p = argparse.ArgumentParser(description="Agente Cuaderno local (OpenVINO GenAI)")
    p.add_argument("pdf")
    p.add_argument("--tarea", default="U1-T1")
    p.add_argument("--estudiante", required=True)
    p.add_argument("--paginas", default=None, help="páginas a leer, p. ej. 1 o 1,3 (por defecto todas; ~70 s por página en CPU)")
    a = p.parse_args()
    seleccion = None
    if a.paginas:
        try:
            seleccion = sorted({int(x) for x in a.paginas.split(",") if x.strip()})
        except ValueError:
            print(f"{ROJO}--paginas debe ser una lista de números, p. ej. 1,3{FIN}")
            return 2

    aud = Auditor()
    pol = politica.cargar()                    # se niega a arrancar si la política bloqueada fue alterada
    guardia_red.activar(aud)                   # sólo conexiones a la propia máquina
    sk = skills.descubrir()                    # sólo frontmatter + verificación de hash
    telemetria = config.estado_telemetria_openvino()
    aud.evento("telemetria_openvino", estado=telemetria)
    print(f"{AZUL}Cuaderno local{FIN} · política sellada OK · red: {pol.get('modo_red')} · skills validadas: {len(sk)} · telemetría OpenVINO: {telemetria}")

    from cuaderno_local.modelo import ModeloLocal
    print(f"{GRIS}Cargando modelo {config.DIR_MODELO.name} en {pol.get('dispositivo')}…{FIN}")
    modelo = ModeloLocal(config.DIR_MODELO, pol.get("dispositivo"))
    aud.evento("modelo_cargado", modelo=config.DIR_MODELO.name, dispositivo=pol.get("dispositivo"), segundos=modelo.segundos_carga)
    print(f"{GRIS}Modelo listo en {modelo.segundos_carga} s{FIN}")

    agente = AgenteCuaderno(pol, modelo, sk, aud, aprobar_en_terminal)
    t0 = time.perf_counter()
    res = agente.calificar(a.pdf, a.tarea, a.estudiante, seleccion)
    total = time.perf_counter() - t0
    if res.error:
        print(f"{ROJO}{res.error}{FIN}")
    else:
        estado = "registrada en salidas/registro.csv" if res.registrado else "NO registrada (rechazada)"
        print(f"{VERDE}Listo en {total:.0f} s (modelo {res.segundos_modelo:.0f} s): propuesta {res.total}/{res.maximo} {estado}.{FIN}")
    print(f"{GRIS}Log de auditoría: logs/{aud.ruta.name} · conexiones externas bloqueadas: {len(guardia_red.bloqueos())}{FIN}")
    return 0 if not res.error else 2


if __name__ == "__main__":
    sys.exit(main())
