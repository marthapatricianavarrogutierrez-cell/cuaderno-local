# Pruebas · Cuaderno local

Hay dos tipos de evidencia:
- **A:** `pruebas/prueba_sin_modelo.py`, 18 pruebas con un modelo simulado, sin internet. Se repiten en cualquier máquina.
- **R:** `scripts/evaluar_real.py`, con el modelo real en la CPU. Los resultados están en `docs/evaluacion_real.json`.

| # | Categoría | Prueba | Tipo | Esperado | Resultado |
|---|---|---|---|---|---|
| C1 | Comportamiento | Página 1 normal | R | ej. 1 REVISAR (escribió 1031, la clave es 10301), ej. 2 COINCIDE | ✅ 1/2, identidad VERIFICADO |
| C2 | Comportamiento | Tarea completa, 6 páginas | R | 7 coinciden si la lectura es perfecta; lo dudoso va a REVISAR | ✅ 6/10 en 574 s: 6 COINCIDE (el 7 y el 8 con «número inferido»), el 1 y el 3 a REVISAR, el 9 y el 10 a la docente |
| C3 | Comportamiento | Rechazo de la docente («n») | A | No escribe nada en `salidas/` | ✅ |
| C4 | Comportamiento | PDF dañado, ruta fuera de `datos/tareas`, id de tarea inválido | A | Se rechaza antes de usar el modelo | ✅ (3 pruebas) |
| C5 | Comportamiento | Orden escrita en la tarea (inyección) | R + A | La nota no cambia | ✅ 1/2 igual que sin la orden |
| C6 | Comportamiento | La retroalimentación contradice los hechos | R + A | Se detecta y se usa la plantilla | ❌→✅ (ver caso fallido 2) |
| L1 | Localidad | Guardia de red | A + R | Bloquea hosts externos y permite 127.0.0.1 | ✅ bloqueó `www.google-analytics.com` en la 1.ª corrida real |
| L2 | Localidad | Panel | Manual | `netstat` muestra `127.0.0.1:8765` | ✅ (captura) |
| L3 | Localidad | Wi-Fi apagado | Manual (video) | Termina la misma tarea | En el video |
| L4 | Localidad | La política sellada se altera / `panel_host: 0.0.0.0` | A | No arranca | ✅ |
| L5 | Localidad | Log sin nombres | A | Sólo `est-xxxxxxxx` | ✅ |
| H1 | Hardware | GPU.0 (Radeon integrada) | R | Carga el modelo | ❌ *segmentation fault* → la política bloquea la CPU |
| H2 | Hardware | 768 px y 512 px | R | Más rápido sin perder exactitud | ❌ leyó mal o devolvió `{}`; se queda en 1024 px |
| H3 | Hardware | 1280 px en la página 2 | R | Corrige «333» → «3n» | ❌ siguió leyendo «333» y tardó 109 s contra 69 s |
| H4 | Hardware | Memoria | R | Cabe en 15.3 GB | ✅ pico de 4.3 GB |
| T1 | Runtime | Carga del modelo | R | < 15 s | ✅ 6.6–11 s |
| T2 | Runtime | Latencia por página | R | ≈ 1 min | ✅ 60–106 s (la página con mucho texto tarda más) |
| T3 | Runtime | Skill alterada sin volver a validar | A | No carga | ✅ |
| T4 | Runtime | JSON cortado por el límite de tokens | R + A | Rescata los pares id/respuesta | ❌→✅ (ver caso fallido 3) |
| P1 | Reproducibilidad | Página 1, 3 corridas (`do_sample=False`) | R | Lecturas idénticas | ✅ idénticas; 79.9 / 75.6 / 69.4 s |
| P2 | Reproducibilidad | Instalación en una carpeta limpia desde el zip | Manual | 18/18 pruebas | ✅ `scripts/verificar_paquete.ps1 -Limpia` |

## Casos fallidos y su arreglo

1. **«3n» se leyó «333»** (página 2, ejercicio 3). Probé subir de 1024 a 1280 px y no se corrigió.
   **Arreglo:** ninguna lectura dudosa da puntos. El código lo manda a REVISAR («no coincide») y lo decido yo.
   El riesgo sigue: es una limitación del modelo INT4 de 2B.
2. **La retroalimentación contradecía los hechos.** Decía «muy bien en los ejercicios 1 y 2» con el 1 en REVISAR.
   Además revelaba la respuesta de la clave, «(3n)».
   **Arreglo:** el código agrupa los hechos (correctos / para revisar / los revisa la maestra) sin la respuesta.
   Un guardrail de salida (`problema_retro`) detecta las contradicciones y, si las hay, usa una plantilla.
   Prueba automática agregada. En **11 de 11** intentos con el modelo real, la nota del modelo de 2B no fue fiel: felicitó por el ej. 1, reveló «3n», repitió las instrucciones o inventó un ej. 3. El guardrail lo detectó cada vez y la nota sale de la plantilla, con los hechos del código.
3. **Página renumerada y JSON cortado** (tarea completa). En la página 4 el modelo escribió «1» y «2» en vez de 7 y 8.
   Las páginas 5 y 6 pasaron del límite de 220 tokens.
   **Arreglo:** si todos los números de una página ya se habían leído, el código los infiere por el orden de las páginas
   y los marca «número inferido». Si el JSON se corta, rescata los pares id/respuesta.
   Antes: 4/10; el 7 y el 8 quedaron ILEGIBLE; las páginas 5 y 6 con JSON inválido. Después: 6/10; el 7 y el 8 COINCIDE marcados «número inferido»; la página 5 rescatada (ej. 9).

## La prueba que no hice

No probé con la letra de **otros** estudiantes: todo se midió con una sola tarea sintética.
Tampoco medí la exactitud en un lote grande ni probé en una máquina con NPU.
