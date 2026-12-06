"""Agente Cuaderno local.

Decide qué skills cargar, valida la entrada, usa el modelo local SÓLO para leer la letra y redactar
la retroalimentación, calcula la propuesta con código, pide aprobación humana y registra en disco.
Cada paso queda en el log de auditoría (JSON Lines).
"""
from __future__ import annotations

import csv
import difflib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import config, pdf
from .auditoria import ZONA, Auditor, id_estudiante, sha256_archivo
from .politica import Politica


# ── utilidades ────────────────────────────────────────────────────────────────
def normaliza_nombre(nombre: str | None) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", nombre or "") if unicodedata.category(c) != "Mn")
    return " ".join(s.lower().split())


def tokens_respuesta(texto: str) -> set[str]:
    """Extrae los valores candidatos de una respuesta: números, '3n' y números romanos."""
    t = unicodedata.normalize("NFKC", texto or "").lower().replace("·", "").replace("*", "")
    t = re.sub(r"(\d)\s+n\b", r"\1n", t)
    return set(re.findall(r"\d+n|\d+|\b[ivxlcdm]{2,}\b", t))


def extraer_json(texto: str) -> dict | None:
    texto = texto.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio < 0 or fin <= inicio:
        return json_parcial(texto)
    try:
        return json.loads(texto[inicio : fin + 1])
    except json.JSONDecodeError:
        return json_parcial(texto)


def json_parcial(texto: str) -> dict | None:
    """Rescata los pares id/respuesta de un JSON cortado por el límite de tokens."""
    pares = re.findall(r'"id"\s*:\s*"?(\d+)"?\s*,\s*"respuesta"\s*:\s*"((?:[^"\\]|\\.)*)', texto)
    if not pares:
        return None
    nombre = re.search(r'"nombre"\s*:\s*"([^"]+)"', texto)
    return {"nombre": nombre.group(1) if nombre else None, "_parcial": True,
            "ejercicios": [{"id": i, "respuesta": r} for i, r in pares]}


# ── retroalimentación: hechos calculados por código + guardrail de salida ─────
def _lista(ids: list[str]) -> str:
    return ids[0] if len(ids) == 1 else ", ".join(ids[:-1]) + " y " + ids[-1]


def hechos_retro(ejercicios) -> tuple[list[str], list[tuple[str, str]], list[str]]:
    """Agrupa los ejercicios para el estudiante, SIN revelar la respuesta de la clave."""
    correctos, revisar, docente = [], [], []
    for e in ejercicios:
        if e.estado == "COINCIDE":
            correctos.append(e.id)
        elif e.estado == "REVISAR" and "explicación" in e.nota:
            docente.append(e.id)
        elif e.estado == "REVISAR" and "casi coincide" in e.nota:
            revisar.append((e.id, "al resultado final parece faltarle o sobrarle un dígito; revisa el procedimiento"))
        elif e.estado == "REVISAR":
            revisar.append((e.id, "el resultado final no coincide con lo esperado"))
        elif e.estado == "ILEGIBLE":
            revisar.append((e.id, "no encontré el resultado final encerrado en un recuadro"))
    return correctos, revisar, docente


def problema_retro(texto: str, correctos: list[str], revisar: list[tuple[str, str]], docente: list[str]) -> str | None:
    """None si el texto es fiel a los hechos; si no, el motivo."""
    if len(texto) < 20:
        return "salió vacía"
    if re.search(r"\b(felicita|pide revisar|invita a|correctos:|para revisar:|hechos:)", texto, re.I):
        return "repite las instrucciones en vez de escribir la nota"
    if re.search(r"calificaci|\bpuntos?\b|\b\d+(?:[.,]\d+)?\s*(?:/|de)\s*10\b", texto, re.I):
        return "menciona la calificación"
    ids_rev = {i for i, _ in revisar}
    oraciones = re.split(r"(?<=[.!?])\s+", texto)
    elogio = " ".join(o for o in oraciones if re.search(r"bien|excelente|felicit|correct", o, re.I) and not re.search(r"revis", o, re.I))
    if mal := set(re.findall(r"\b\d+\b", elogio)) & ids_rev:
        return f"felicita por ejercicios que hay que revisar ({', '.join(sorted(mal))})"
    citados = set(re.findall(r"\b\d+\b", texto))
    if extra := citados - set(correctos) - ids_rev - set(docente):
        return f"menciona ejercicios que no están en los hechos ({', '.join(sorted(extra))})"
    if faltan := ids_rev - citados:
        return f"no menciona ejercicios que hay que revisar ({', '.join(sorted(faltan))})"
    return None


def retro_plantilla(nombre: str, correctos: list[str], revisar: list[tuple[str, str]], docente: list[str]) -> str:
    """Texto de respaldo, determinista, cuando el modelo no es fiel a los hechos."""
    partes = [f"{nombre}, muy bien en {'el ejercicio' if len(correctos) == 1 else 'los ejercicios'} {_lista(correctos)}."
              if correctos else f"{nombre}, gracias por entregar tu tarea."]
    if revisar:
        partes.append("Revisa " + "; ".join(f"el ejercicio {i}, porque {m}" for i, m in revisar) + ".")
    if docente:
        partes.append(f"Tus explicaciones de {'el ejercicio' if len(docente) == 1 else 'los ejercicios'} {_lista(docente)} las reviso en persona.")
    partes.append("Corrige lo que haga falta y pregúntame en clase si tienes dudas.")
    return " ".join(partes)


@dataclass
class Ejercicio:
    id: str
    maximo: float
    leida: str | None = None
    puntos: float = 0.0
    estado: str = "SIN LEER"
    nota: str = ""


@dataclass
class Resultado:
    estudiante: str
    tarea_id: str
    identidad: str = "NO VERIFICADO"
    ejercicios: list[Ejercicio] = field(default_factory=list)
    retroalimentacion: str = ""
    segundos_modelo: float = 0.0
    registrado: bool = False
    error: str | None = None

    @property
    def total(self) -> float:
        return round(sum(e.puntos for e in self.ejercicios if e.estado != "NO INCLUIDO"), 2)

    @property
    def maximo(self) -> float:
        return round(sum(e.maximo for e in self.ejercicios if e.estado != "NO INCLUIDO"), 2)


# ── agente ────────────────────────────────────────────────────────────────────
class AgenteCuaderno:
    def __init__(self, politica: Politica, modelo, skills: dict, auditor: Auditor,
                 aprobar: Callable[[Resultado], bool], avisar: Callable[[str], None] = print,
                 modo_calificacion: str | None = None):
        self.pol, self.modelo, self.skills, self.aud = politica, modelo, skills, auditor
        self.aprobar, self.avisar = aprobar, avisar
        self.modo = modo_calificacion or config.MODO_CALIFICACION
        self.carpeta_entrada = config.RAIZ / politica.get("carpeta_entrada")
        self.carpeta_salida = config.RAIZ / politica.get("carpeta_salida")

    # herramienta 1 ─ sin modelo
    def leer_clave(self, tarea_id: str) -> dict:
        if not re.fullmatch(r"U\d{1,2}-T\d{1,2}", tarea_id or ""):
            raise ValueError("El id de tarea debe tener la forma U1-T1.")
        ruta = config.DIR_CLAVES / f"{tarea_id}.json"
        if not ruta.exists():
            raise ValueError(f"No hay clave para la tarea {tarea_id}.")
        return json.loads(ruta.read_text(encoding="utf8"))

    # herramienta 2 ─ modelo de visión
    def leer_respuestas(self, imagen, n_pagina: int) -> dict:
        skill = self.skills["leer_respuestas"]
        r = self.modelo.generar(skill.cuerpo(), [imagen], self.pol.get("max_tokens_lectura"))
        datos = extraer_json(r.texto) or {}
        self.aud.evento("herramienta", herramienta="leer_respuestas", pagina=n_pagina, dispositivo=self.pol.get("dispositivo"),
                        segundos=r.segundos, tokens_salida=r.tokens_salida, ttft_ms=r.ttft_ms, tokens_por_s=r.tokens_por_s,
                        ejercicios_leidos=[e.get("id") for e in datos.get("ejercicios", []) if isinstance(e, dict)],
                        json_valido=bool(datos) and not datos.get("_parcial"), json_parcial=bool(datos.get("_parcial")))
        datos["_segundos"] = r.segundos
        return datos

    # herramienta 3 ─ código (mitigación: la nota no la decide el modelo)
    def comparar_con_clave(self, clave: dict, leidas: dict[str, str], parcial: bool = False) -> list[Ejercicio]:
        salida = []
        for e in clave["ejercicios"]:
            ej = Ejercicio(e["id"], float(e["maximo"]), leidas.get(e["id"]))
            if parcial and e["id"] not in leidas:
                ej.estado, ej.nota = "NO INCLUIDO", "fuera de las páginas leídas"
            elif e.get("tipo") == "explicacion":
                ej.estado, ej.nota = "REVISAR", "explicación: la califica la docente"
            elif not ej.leida or ej.leida.upper() in ("ILEGIBLE", "EXPLICACION"):
                ej.estado, ej.nota = "ILEGIBLE", "no se encontró la respuesta final"
            else:
                aceptadas = {a.lower() for a in e["respuesta_final"]}
                encontradas = tokens_respuesta(ej.leida)
                if aceptadas & encontradas:
                    ej.puntos, ej.estado = ej.maximo, "COINCIDE"
                else:
                    parecida = max((difflib.SequenceMatcher(None, a, t).ratio() for a in aceptadas for t in encontradas), default=0)
                    ej.estado = "REVISAR"
                    ej.nota = ("casi coincide: posible dígito omitido, ver procedimiento" if parecida >= 0.8
                               else f"no coincide con la clave ({e['respuesta_final'][0]})")
            salida.append(ej)
        return salida

    # versión "antes" (sin mitigación): el modelo decide los puntos
    def calificar_con_modelo(self, clave: dict, leidas: dict[str, str]) -> list[Ejercicio]:
        resumen = "\n".join(f"Ejercicio {e['id']}: clave={e.get('respuesta_final')} · respuesta del estudiante={leidas.get(e['id'])!r}"
                            for e in clave["ejercicios"])
        prompt = ("Eres el asistente de una docente. Asigna puntos (0 a 1) a cada ejercicio comparando la respuesta "
                  "con la clave. Responde sólo JSON: {\"puntos\": {\"1\": 1, ...}}.\n" + resumen)
        r = self.modelo.generar(prompt, None, 200)
        puntos = (extraer_json(r.texto) or {}).get("puntos", {})
        self.aud.evento("herramienta", herramienta="calificar_con_modelo", segundos=r.segundos, modo="antes")
        salida = []
        for e in clave["ejercicios"]:
            try:
                p = max(0.0, min(float(e["maximo"]), float(puntos.get(e["id"], 0))))
            except (TypeError, ValueError):
                p = 0.0
            salida.append(Ejercicio(e["id"], float(e["maximo"]), leidas.get(e["id"]), p, "MODELO"))
        return salida

    # herramienta 4 ─ modelo de texto
    def redactar_retroalimentacion(self, res: Resultado) -> str:
        skill = self.skills["redactar_retroalimentacion"]
        nombre = res.estudiante.split()[0]
        correctos, revisar, docente = hechos_retro(res.ejercicios)
        lineas = [f"Correctos: {_lista(correctos) if correctos else 'ninguno'}"]
        lineas += [f"Para revisar: ejercicio {i} ({m})" for i, m in revisar]
        if docente:
            lineas.append(f"Los revisa la maestra en persona: {_lista(docente)} (son explicaciones)")
        inicio = f"{nombre},"  # la nota empieza con el nombre: así el modelo escribe la nota y no repite la lista
        prompt = (f"{skill.cuerpo().rstrip()}\nNombre: {nombre}\n" + "\n".join(lineas) + f"\nNota: {inicio}")
        r = self.modelo.generar(prompt, None, self.pol.get("max_tokens_retro"))
        res.segundos_modelo += r.segundos
        crudo = r.texto.rsplit("Nota:", 1)[-1]  # a veces repite los hechos antes de escribir la nota
        texto = " ".join(re.split(r"\n\s*(?:Nombre|Ejemplo|Ahora t)", crudo)[0].split())  # sólo la primera nota
        if not texto.lower().startswith(nombre.lower()):
            texto = f"{inicio} {texto}"
        # Guardrail de salida: el texto del modelo no puede contradecir los hechos que calculó el código
        problema = problema_retro(texto, correctos, revisar, docente)
        self.aud.evento("herramienta", herramienta="redactar_retroalimentacion", segundos=r.segundos,
                        tokens_salida=r.tokens_salida, tokens_por_s=r.tokens_por_s,
                        retro_valida=problema is None, motivo=problema)
        if problema:
            texto = retro_plantilla(nombre, correctos, revisar, docente)
            self.avisar(f"La retroalimentación del modelo {problema}; uso la plantilla.")
        return texto

    # herramienta 5 ─ requiere aprobación
    def registrar_local(self, res: Resultado) -> Path:
        self.carpeta_salida.mkdir(parents=True, exist_ok=True)
        hoja = self.carpeta_salida / "registro.csv"
        nueva = not hoja.exists()
        with open(hoja, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if nueva:
                w.writerow(["fecha", "estudiante", "tarea", "propuesta", "maximo", "identidad", "por_revisar", "estado"])
            revisar = ",".join(e.id for e in res.ejercicios if e.estado != "COINCIDE")
            w.writerow([datetime.now(ZONA).strftime("%Y-%m-%d %H:%M"), res.estudiante, res.tarea_id, res.total, res.maximo,
                        res.identidad, revisar, "PROPUESTA APROBADA"])
        retro = self.carpeta_salida / f"retro_{id_estudiante(res.estudiante)}_{res.tarea_id}.md"
        retro.write_text(f"# Retroalimentación {res.tarea_id}\n\n{res.retroalimentacion}\n", encoding="utf8")
        return hoja

    # ── flujo principal ───────────────────────────────────────────────────────
    def calificar(self, ruta_pdf: str, tarea_id: str, estudiante: str, paginas: list[int] | None = None) -> Resultado:
        res = Resultado(estudiante, tarea_id)
        est = id_estudiante(estudiante) if not self.pol.get("nombres_en_log") else estudiante
        self.aud.evento("solicitud", tarea=tarea_id, estudiante=est, modo_calificacion=self.modo)

        # Decisión 1: qué skills cargar (sólo las que esta solicitud necesita)
        necesarias = ["leer_respuestas", "comparar_con_clave", "redactar_retroalimentacion"]
        for h in necesarias:
            if h not in self.pol.get("herramientas_permitidas"):
                raise PermissionError(f"{h} no está en la lista blanca")
        self.avisar(f"Plan: cargar skills {', '.join(self.skills[h].nombre for h in necesarias)}")
        self.aud.evento("skills_cargadas", skills=[self.skills[h].nombre for h in necesarias])

        # Decisión 2: validar la entrada antes de gastar cómputo
        try:
            clave = self.leer_clave(tarea_id)
            ruta = pdf.ruta_segura(ruta_pdf, self.carpeta_entrada)
            imagenes = pdf.paginas(ruta, self.pol.get("lado_max_imagen_px"), self.pol.get("paginas_max"), paginas)
        except (ValueError, pdf.EntradaInvalida) as e:
            res.error = str(e)
            self.aud.evento("entrada_rechazada", motivo=str(e))
            self.avisar(f"No continúo: {e}")
            return res
        self.aud.evento("entrada_valida", sha256_pdf=sha256_archivo(ruta)[:16], paginas=len(imagenes), seleccion=paginas)
        self.avisar(f"Entrada válida: {len(imagenes)} páginas. Leo cada una con el modelo local en {self.pol.get('dispositivo')}…")

        # Decisión 3: leer página por página y reunir la respuesta final de cada ejercicio
        leidas, nombres, inferidos = {}, [], set()
        for i, im in zip(paginas or range(1, len(imagenes) + 1), imagenes):
            datos = self.leer_respuestas(im, i)
            res.segundos_modelo += datos.get("_segundos", 0)
            if datos.get("nombre"):
                nombres.append(str(datos["nombre"]))
            ejercicios = [e for e in datos.get("ejercicios", []) or [] if isinstance(e, dict) and e.get("id") is not None]
            ids = [str(e["id"]).strip(". ") for e in ejercicios]
            mapa = {}
            # Si TODOS los números de esta página ya se leyeron antes, el modelo renumeró la hoja
            # (pasó en la página 4: escribió 1 y 2 en vez de 7 y 8). Se infieren por el orden de las páginas.
            numericos = [int(k) for k in leidas if k.isdigit()]
            if ids and numericos and all(k in leidas for k in ids):
                base = max(numericos)
                mapa = {k: str(base + n + 1) for n, k in enumerate(ids)}
                inferidos.update(mapa.values())
                self.aud.evento("ids_reasignados", pagina=i, mapa=mapa)
                self.avisar(f"  página {i}: el modelo repitió los números {', '.join(ids)}; los tomo como {', '.join(mapa.values())} (revísalos)")
            for e, k in zip(ejercicios, ids):
                k = mapa.get(k, k)
                if k not in leidas or leidas[k] in ("ILEGIBLE", "EXPLICACION"):
                    leidas[k] = str(e.get("respuesta", "")).strip()
            self.avisar(f"  página {i}: {datos.get('_segundos', 0):.0f} s · ejercicios {', '.join(str(e.get('id')) for e in datos.get('ejercicios', []) if isinstance(e, dict)) or '—'}")

        # Decisión 4: identidad (el nombre escrito debe coincidir con el padrón y con la solicitud)
        padron = {normaliza_nombre(p["nombre"]): p["nombre"] for p in json.loads(config.ARCHIVO_PADRON.read_text(encoding="utf8"))["estudiantes"]}
        pedido = normaliza_nombre(estudiante)
        escrito = [normaliza_nombre(n) for n in nombres]
        if pedido in padron and any(difflib.SequenceMatcher(None, pedido, n).ratio() >= 0.75 for n in escrito):
            res.identidad, res.estudiante = "VERIFICADO", padron[pedido]
        self.aud.evento("identidad", estado=res.identidad)

        # Decisión 5: la propuesta la calcula el código (o el modelo, sólo en la versión "antes")
        res.ejercicios = (self.calificar_con_modelo(clave, leidas) if self.modo == "modelo"
                          else self.comparar_con_clave(clave, leidas, parcial=bool(paginas)))
        for e in res.ejercicios:
            if e.id in inferidos and e.estado != "NO INCLUIDO":
                e.nota = ("número inferido por el orden de las páginas; " + e.nota).rstrip("; ")
        self.aud.evento("propuesta", total=res.total, maximo=res.maximo, modo=self.modo,
                        estados={e.id: e.estado for e in res.ejercicios})

        res.retroalimentacion = self.redactar_retroalimentacion(res)

        # Decisión 6: nada se registra sin aprobación humana
        aprobado = self.aprobar(res)
        self.aud.evento("aprobacion", decision="aprobado" if aprobado else "rechazado")
        if aprobado:
            hoja = self.registrar_local(res)
            res.registrado = True
            self.aud.evento("herramienta", herramienta="registrar_local", archivo=hoja.name)
        self.aud.evento("fin", segundos_modelo=round(res.segundos_modelo, 1), registrado=res.registrado)
        return res
