# SOVEREIGNTY · Cuaderno local

## 1. Afirmación

**Offline-capable y local-first.** Con el modelo ya convertido, toda la revisión de una tarea ocurre en
la laptop de la docente: leer el PDF, transcribir, comparar con la clave, redactar la retroalimentación,
aprobar, registrar y dejar el log. Funciona con el Wi-Fi apagado.

**No** afirmamos «100 % privado» ni «soberano» sin matices: un modelo local por sí solo no lo garantiza.
Los datos también pueden salir por la instalación, por la telemetría de las bibliotecas, por el sistema
operativo y por el camino que siguen las tareas antes y después del agente.

## 2. Qué datos sí salen (hallazgo)

En la primera corrida real, la guardia de red del agente (`cuaderno_local/guardia_red.py`) bloqueó y
registró esto **antes de cargar el modelo**:

```json
{"evento": "red_bloqueada", "destino": "www.google-analytics.com"}
```

Lo originó el paquete `openvino-telemetry` (dependencia obligatoria de `openvino`), que envía estadísticas
de uso anónimas. No envía las tareas, pero **sí revela** que en esta máquina se usa OpenVINO y cuándo.

Medidas:
1. `opt_in_out --opt_out` (README, paso 2). Escribe `0` en `%LOCALAPPDATA%\Intel Corporation\openvino_telemetry`.
2. Al arrancar, el agente revisa ese archivo y registra `telemetria_openvino` en el log.
3. La guardia de red sigue activa como segunda barrera: sólo permite 127.0.0.1, ::1 y localhost.

Otros puntos donde salen datos:

| Momento | Qué sale | Hacia dónde |
|---|---|---|
| Instalación (una vez) | IP, versión de Python, nombres de paquetes | pypi.org, download.pytorch.org |
| Descarga del modelo (una vez) | IP, nombre del modelo | huggingface.co |
| Telemetría de OpenVINO (si no se apaga) | Uso anónimo de OpenVINO | google-analytics.com |
| Captura de la tarea | La foto completa del cuaderno, si se escanea con una app que sube a la nube | Fuera del agente |
| Entrega de la retroalimentación | Nombre y comentario, si la docente los envía por correo o por el LMS | Fuera del agente |
| Sistema operativo | Diagnósticos de Windows, antivirus en la nube | Fuera del control del agente |

## 3. Conteo de componentes

**13 de 18 componentes son locales.**

| # | Componente | ¿Local? |
|---|---|---|
| 1 | Validación del PDF y conversión a imágenes (PyMuPDF) | Sí |
| 2 | Modelo de visión + lenguaje (OpenVINO GenAI, CPU) | Sí |
| 3 | Tokenizador/detokenizador (OpenVINO Tokenizers) | Sí |
| 4 | Skills (`SKILL.md`, verificadas con `skills.lock`) | Sí |
| 5 | Política y sello (`politica.yaml`, `politica.lock`) | Sí |
| 6 | Clave de respuestas | Sí |
| 7 | Padrón de estudiantes | Sí |
| 8 | Comparación y calificación (código) | Sí |
| 9 | Retroalimentación (modelo local) | Sí |
| 10 | Aprobación humana (terminal) | Sí |
| 11 | Registro (`salidas/registro.csv`) | Sí |
| 12 | Log de auditoría JSONL | Sí |
| 13 | Panel de sólo lectura (127.0.0.1:8765) | Sí |
| 14 | Instalación de paquetes (PyPI) | **No**, una vez |
| 15 | Descarga del modelo (Hugging Face) | **No**, una vez |
| 16 | Telemetría de OpenVINO | **No** (apagada y bloqueada) |
| 17 | Captura o escaneo de la tarea | **No** depende del agente |
| 18 | Entrega de la retroalimentación al estudiante | **No**, fuera del agente |

## 4. Política: bloqueada contra ajustable (`politica/politica.yaml`)

| Sección | Claves | Quién la cambia |
|---|---|---|
| **bloqueadas** (selladas con SHA-256 en `politica.lock`; si cambian, el agente no arranca) | `modo_red: sin_salida` · `hosts_permitidos` · `panel_host: 127.0.0.1` · `dispositivos_permitidos: [CPU]` · `herramientas_permitidas` (lista blanca de 5) · `requiere_aprobacion: [registrar_local]` · `calificacion_la_decide: codigo` · `carpeta_entrada` y `carpeta_salida` · `nombres_en_log: false` | Sólo quien vuelve a sellar con `scripts/sellar_politica.py` y lo justifica en el repositorio |
| **configurables** | `dispositivo` · `max_tokens_lectura` · `max_tokens_retro` · `lado_max_imagen_px` · `paginas_max` · `panel_puerto` | La docente, sin volver a sellar; se validan los rangos al arrancar |

Aunque se volviera a sellar, `panel_host: 0.0.0.0` se rechaza en el código (prueba automática).

## 5. Verificación

- `SHA256SUMS.txt` contiene la huella de cada archivo del paquete. `scripts/verificar_paquete.ps1` la comprueba.
- `sbom.cdx.json` (CycloneDX 1.5) lista los paquetes con su versión, el modelo con la huella de cada
  `.bin`/`.xml` y las huellas de las skills y de la política.
- Del modelo original se comprobó la huella de `model.safetensors` contra la que publica Hugging Face.

## 6. Decisión de liberación

**Liberar como piloto controlado**: una docente, en su propia laptop, con datos sintéticos o con tareas de
su grupo, siempre con aprobación humana. **No** se libera como herramienta general para la escuela.

| Se apoya en evidencia | Se apoya en confianza |
|---|---|
| 18/18 pruebas sin modelo (reglas, política, skills, guardia de red) | La guardia de red corre dentro del proceso; un componente nativo (C++) podría saltarla. No sustituye un firewall |
| Corridas reales con el modelo: reproducibilidad, mitigación antes/después, tarea completa (`docs/evaluacion_real.json`) | Sólo se probó con la letra de **una** estudiante sintética; no sabemos cómo lee otras letras |
| Wi-Fi apagado: la tarea se completa | El apagado de la telemetría depende de un archivo en el perfil del usuario |
| `netstat`: el panel escucha sólo en 127.0.0.1 | El paquete no está firmado; la huella sólo prueba que no cambió, no quién lo hizo |
| Huellas SHA-256 del paquete y del modelo | La licencia Apache-2.0 y la tarjeta del modelo se tomaron de lo que publica Hugging Face |

**Qué impediría una liberación real:** falta probar con letras de muchos estudiantes y medir la exactitud;
falta una regla de firewall del sistema (no sólo la guardia en Python); falta el aviso de privacidad y el
consentimiento de la escuela y de las familias; y la latencia (≈ 1 min por página) obliga a revisar por lotes.
