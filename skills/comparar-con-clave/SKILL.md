---
name: comparar-con-clave
description: Compara las respuestas transcritas con la clave de la docente y propone una calificación; la regla la aplica el código, no el modelo.
herramienta: comparar_con_clave
---

# Comparar con la clave

Esta skill no usa el modelo. El código aplica la regla de la docente:

| Situación | Puntos propuestos | Estado |
|---|---|---|
| La respuesta final coincide con la clave (normalizada: sin espacios, unidades ni mayúsculas) | máximo del ejercicio | COINCIDE |
| La respuesta no coincide | 0 | REVISAR (la docente ve el procedimiento) |
| Ejercicio de explicación (9 y 10) | 0 | REVISAR (lo califica la docente) |
| No se leyó la respuesta | 0 | ILEGIBLE |

El total es una **propuesta**. Nada se registra sin la aprobación de la docente.
