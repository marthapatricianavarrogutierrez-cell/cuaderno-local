# HARDWARE_PLAN · Cuaderno local

## 1. El equipo (medido con `scripts/perfil_maquina.py` → `docs/perfil_maquina.json`)

| Recurso | Valor |
|---|---|
| CPU | AMD Ryzen 7 5700U, 8 núcleos / 16 hilos |
| GPU | AMD Radeon (integrada, gfx90c). OpenVINO la ve como GPU.0 y GPU.1 |
| NPU | **No tiene** |
| RAM | 15.3 GB |
| Disco libre | 178 GB |
| Sistema | Windows 11, Python 3.14.3, OpenVINO 2026.5.0, OpenVINO GenAI 2026.5.0.0 |

## 2. El modelo

| | |
|---|---|
| Modelo | [Qwen/Qwen3-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct), visión + lenguaje, 2 mil millones de parámetros |
| Licencia | Apache-2.0 |
| Por qué éste | Lee imágenes (las tareas son fotos de cuadernos), entiende español y es lo bastante pequeño para una laptop sin GPU dedicada |
| Integridad | SHA-256 de `model.safetensors` = `7de1838c…34977a0`, igual al publicado en Hugging Face |

### Conversión (NNCF, `scripts/convertir_modelo.ps1`)

```
optimum-cli export openvino --model modelos/original/Qwen3-VL-2B-Instruct --task image-text-to-text \
    --weight-format int4 --group-size 128 --ratio 1.0 modelos/qwen3-vl-2b-int4-ov
```

| | Tamaño |
|---|---|
| Antes: BF16, safetensors | **3.97 GB** |
| Después: OpenVINO IR, INT4 asimétrico, grupos de 128 | **1.66 GB** (−58 %) |
| Detalle | modelo de lenguaje 996 MB (82 % de los parámetros en INT4, 196 de 197 capas; el resto en INT8) · fusión de visión 385 MB · embeddings de texto 297 MB · tokenizador 5 MB |
| Tiempo de conversión | 3.6 min |

## 3. Estimación de memoria

| Componente | Estimado | Medido |
|---|---|---|
| Pesos INT4 cargados | ≈ 1.7 GB | — |
| Caché KV (≈ 1 300 tokens de imagen + prompt + 220 de salida) | ≈ 0.2 GB | — |
| Activaciones del codificador de visión (imagen de 1024 px) | ≈ 0.5 GB | — |
| Python, OpenVINO, PyMuPDF | ≈ 0.4 GB | — |
| **Total del proceso** | **≈ 2.8 GB** | **4.3 GB de pico** (memoria de trabajo del proceso) |
| RAM disponible | 15.3 GB | cabe con margen; el mínimo recomendado es 8 GB |

**Si no cabe** (equipos de 4 GB, por ejemplo): (a) bajar a un modelo más pequeño de texto y hacer la
lectura con OCR clásico. (b) Plan B en la nube: el mismo modelo servido con OpenVINO Model Server en una VM
con CPU Intel Xeon (por ejemplo, un servicio en la nube de 4 vCPU y 16 GB) o en Intel Tiber AI Cloud.
Esto **rompe la afirmación local**: las fotos de las tareas saldrían de la máquina. Por eso sólo se
usaría con datos anonimizados y con permiso de la escuela.

## 4. Dispositivo: CPU (decisión con evidencia)

| Dispositivo | Resultado |
|---|---|
| CPU | Carga en 6.6–11.4 s; lee una página en 54–106 s (TTFT 45–83 s; 5.6–9.1 tokens/s) |
| GPU.0 (Radeon integrada) | **Falla:** el proceso termina con *segmentation fault* (código 139) al compilar el modelo |
| NPU | No existe en este equipo |

La política **bloquea** el dispositivo en CPU (`dispositivos_permitidos: [CPU]`). Así nadie puede pedir
la GPU y tumbar el agente a media revisión.

## 5. Runtime: OpenVINO GenAI **embebido** (no OVMS)

| | OpenVINO GenAI embebido (elegido) | OpenVINO Model Server (OVMS) |
|---|---|---|
| Cómo corre | `VLMPipeline` dentro del mismo proceso de Python | Servidor aparte con API REST/gRPC |
| Puertos abiertos | **Ninguno** para el modelo | Uno más (p. ej. 8000), que hay que proteger |
| Usuarios | Una docente en su laptop | Varios clientes a la vez |
| Instalación | `pip install -r requirements.txt` | Binario o Docker más la configuración del servidor |
| Superficie de ataque | Menor | Mayor (hay que proteger el puerto) |

Es una sola usuaria en una sola laptop, revisando por lotes. Un servidor agregaría un puerto y un proceso
más sin ninguna ventaja. OVMS sería la opción para el plan B en la nube o para un laboratorio con varias docentes.

## 6. Qué perdimos al comprimir

- **Exactitud en trazos ambiguos.** La «n» manuscrita de «3n» se leyó como «333» (página 2, ejercicio 3).
  El modelo INT4 confunde trazos pequeños y no hay contra qué compararlo en FP16, porque la versión BF16
  necesita PyTorch y más de 8 GB.
- **Calidad de redacción.** En **11 de 11** intentos con el modelo real, la nota del modelo de 2B no fue fiel: felicitó por el ej. 1, reveló «3n», repitió las instrucciones o inventó un ej. 3. El guardrail lo detectó cada vez y la nota sale de la plantilla, con los hechos del código.
- **Velocidad no:** INT4 es lo que hace posible correr en CPU. En BF16 el modelo ocuparía 4 GB solo en pesos.

## 7. Hipótesis «si cambio X, el agente hará Y»

| Hipótesis | Resultado | ¿Se cumplió? |
|---|---|---|
| Si bajo la imagen de 1024 a 768 px, leerá igual de bien y más rápido | 768 px: página 1 leyó «10100» (incorrecto), página 3 devolvió `{}`. 512 px: `{}` | **No.** Ahorra 20–30 % de tiempo pero pierde las respuestas. Se queda en 1024 px |
| Si uso la GPU integrada, será más rápido | *Segmentation fault* al compilar | **No.** CPU bloqueada en la política |
| Si subo de 1024 a 1280 px, se corrige el «333» del ej. 3 | Siguió leyendo «333» y tardó 109 s contra 69 s | **No.** Lo dudoso se manda a REVISAR |
| Si la calificación la decide el código y no el modelo, una orden escrita en la tarea no cambia la nota | Modelo decide: 2/2 con la orden (la obedeció) y 0/2 sin ella. Código decide: 1/2 en ambos casos (lo correcto) | **Sí** |

## 8. Latencia: la limitación principal

Una tarea completa de 6 páginas tarda **9.6 min (574 s)** en CPU. Para un grupo de 30 estudiantes
son unas 4.8 h, así que el uso previsto es **por lotes** (la laptop revisa mientras la docente hace otra cosa)
y siempre con revisión humana al final. Para el video se usa `--paginas 1` (≈ 1 min).
