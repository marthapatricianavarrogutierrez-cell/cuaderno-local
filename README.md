# Cuaderno local · agente que revisa tareas manuscritas en tu propia computadora

Proyecto de la Unidad 5 del curso *Intel® AI for Future Workforce – Agentic AI* (TecNM Tláhuac).
Autora: Martha Patricia Navarro Gutiérrez.

El agente lee una tarea de matemáticas **escrita a mano** (PDF escaneado). Un modelo de visión y lenguaje
corre **en esta máquina** con OpenVINO GenAI y transcribe las respuestas encerradas en recuadro.
Después el **código** las compara con la clave y propone una calificación. La docente la aprueba en la
terminal antes de que se registre en una hoja local. No usa llaves de API ni servicios en la nube.

> **Afirmación precisa:** *offline-capable* y *local-first*. La inferencia, la calificación, el registro
> y el log corren en la máquina y funcionan con el Wi-Fi apagado. **No** decimos «100 % privado».
> La instalación y la descarga del modelo sí usan internet, y OpenVINO trae telemetría que hay que apagar
> (ver [SOVEREIGNTY.md](SOVEREIGNTY.md)).

Todos los datos son **sintéticos** (estudiantes ficticios y tareas de prueba).

| Documento | Qué contiene |
|---|---|
| [HARDWARE_PLAN.md](HARDWARE_PLAN.md) | Equipo, modelo, conversión INT4, memoria, CPU contra GPU, GenAI embebido contra OVMS, plan B en la nube |
| [SOVEREIGNTY.md](SOVEREIGNTY.md) | Qué es local y qué no, qué datos salen, política bloqueada/ajustable, decisión de liberación |
| [docs/pruebas.md](docs/pruebas.md) | Tabla de pruebas (comportamiento, localidad, hardware, runtime, reproducibilidad) |
| [docs/riesgos.md](docs/riesgos.md) | Matriz de riesgos y la mitigación medida antes/después |
| `sbom.cdx.json` | Inventario de componentes (CycloneDX 1.5) |
| `SHA256SUMS.txt` | Huellas para verificar que el paquete no fue alterado |

---

## 1. Requisitos

- Windows 10/11 (probado) o Linux, con **Python 3.11 o más reciente** (probado con 3.14.3).
- **8 GB de RAM** como mínimo (16 GB recomendados). El agente llega a ocupar unos 4.3 GB mientras trabaja.
- Unos 8 GB libres en disco **sólo durante la conversión** (modelo original de 4.3 GB más el convertido de 1.7 GB).
  Después puedes borrar `modelos/original`.
- CPU x86-64. No necesitas GPU ni NPU.

## 2. Instalar el agente

```powershell
cd cuaderno-local
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\opt_in_out --opt_out        # apaga la telemetría de OpenVINO (ver SOVEREIGNTY.md)
.venv\Scripts\python -m pruebas.prueba_sin_modelo
```

La última línea debe decir `18/18 pruebas pasaron (sin modelo y sin internet)`.

## 3. Descargar y convertir el modelo (una sola vez, con internet)

El repositorio **no incluye el modelo**. El script crea un entorno aparte con PyTorch (en una ruta corta,
porque Windows limita las rutas a 260 caracteres). Luego descarga
[Qwen/Qwen3-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct) (licencia Apache-2.0, 4.3 GB)
y lo convierte a OpenVINO IR con pesos INT4 (NNCF):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\convertir_modelo.ps1
```

Por dentro corre:

```
optimum-cli export openvino --model modelos\original\Qwen3-VL-2B-Instruct --task image-text-to-text ^
    --weight-format int4 --group-size 128 --ratio 1.0 modelos\qwen3-vl-2b-int4-ov
```

Antes medía 3.97 GB (BF16) y después 1.66 GB (INT4). La conversión tardó 3.6 min en un Ryzen 7 5700U.
La salida completa está en `docs/conversion_log.txt`.

Si ya tienes el modelo convertido en otra carpeta, copia `env_example` como `.env` y cambia `CUADERNO_MODELO`.

## 4. Usar el agente (funciona sin internet)

```powershell
.venv\Scripts\python app.py datos\tareas\tarea_yuridia.pdf --tarea U1-T1 --estudiante "Yuridia Valderrama Muñoz" --paginas 1
```

- `--paginas 1` lee sólo la página 1 (alrededor de 1 min en CPU). Sin `--paginas` lee las 6 páginas (unos 9 min).
- El agente muestra la propuesta y pregunta `¿Apruebas registrar esta propuesta? (s/n)`.
  Si respondes `s`, guarda en `salidas/registro.csv` y `salidas/retro_<id>_<tarea>.md`.
- Cada decisión queda en `logs/auditoria-AAAAMMDD.jsonl`, sin el nombre del estudiante (usa `est-xxxxxxxx`).

Panel de sólo lectura con el registro:

```powershell
.venv\Scripts\python panel.py          # http://127.0.0.1:8765  (nunca 0.0.0.0)
```

## 5. Probar que es local

```powershell
netstat -ano | findstr 8765            # debe decir 127.0.0.1:8765, no 0.0.0.0:8765
```

Apaga el Wi-Fi y vuelve a correr el paso 4: la tarea se completa igual. Al final, el agente imprime
cuántas conexiones externas bloqueó su guardia de red.

Evaluación con el modelo real (unos 20 min, escribe `docs/evaluacion_real.json`):

```powershell
.venv\Scripts\python scripts\evaluar_real.py
```

## 6. Verificar el paquete

```powershell
powershell -ExecutionPolicy Bypass -File scripts\verificar_paquete.ps1
```

Comprueba cada archivo contra `SHA256SUMS.txt`. Para verificar la **instalación en una carpeta limpia**
(descomprime, crea el entorno, instala y corre las pruebas), agrega `-Limpia`.

## Estructura

```
app.py                  agente en la terminal (CLI)
panel.py                panel de sólo lectura en 127.0.0.1
cuaderno_local/         agente, modelo (OpenVINO GenAI), política, guardia de red, auditoría, skills, PDF
skills/*/SKILL.md       instrucciones del modelo (validadas con skills/skills.lock)
politica/               politica.yaml (bloqueadas y ajustables) + politica.lock (sello SHA-256)
datos/                  clave, padrón y tareas SINTÉTICAS
pruebas/                18 pruebas sin modelo y sin internet
scripts/                conversión, perfil del equipo, sellado, SBOM, evaluación real, paquete
docs/                   evidencias (perfil, conversión, evaluación, pruebas, riesgos)
```

**No se incluye en el repositorio:** modelos, `.env`, logs ni salidas (pueden contener datos de estudiantes).
