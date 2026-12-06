"""Modelo local: Qwen3-VL-2B-Instruct en INT4, incrustado con OpenVINO GenAI (VLMPipeline) en la CPU.

Se carga una sola vez por proceso. Devuelve el texto y las métricas de rendimiento de cada llamada
(tiempo al primer token, tiempo por token, rendimiento) para el log de auditoría.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class Respuesta:
    texto: str
    segundos: float
    tokens_salida: int
    ttft_ms: float | None
    tpot_ms: float | None
    tokens_por_s: float | None


class ModeloLocal:
    def __init__(self, dir_modelo: Path, dispositivo: str = "CPU"):
        import openvino_genai as ov_genai  # import tardío: las pruebas sin modelo no lo necesitan

        if not (Path(dir_modelo) / "openvino_language_model.xml").exists():
            raise FileNotFoundError(
                f"No encuentro el modelo convertido en {dir_modelo}. Sigue el paso 3 del README "
                "(descargar y convertir con optimum-cli)."
            )
        self._ov_genai = ov_genai
        self.dispositivo = dispositivo
        t0 = time.perf_counter()
        self.pipe = ov_genai.VLMPipeline(str(dir_modelo), dispositivo)
        self.segundos_carga = round(time.perf_counter() - t0, 2)

    def _config(self, max_tokens: int):
        cfg = self._ov_genai.GenerationConfig()
        cfg.max_new_tokens = max_tokens
        cfg.do_sample = False  # salida determinista: misma página, misma lectura
        return cfg

    def generar(self, prompt: str, imagenes: list | None = None, max_tokens: int = 200) -> Respuesta:
        import openvino as ov

        tensores = [ov.Tensor(np.ascontiguousarray(np.array(im.convert("RGB"), dtype=np.uint8)[None])) for im in (imagenes or [])]
        t0 = time.perf_counter()
        if tensores:
            r = self.pipe.generate(prompt, images=tensores, generation_config=self._config(max_tokens))
        else:
            r = self.pipe.generate(prompt, generation_config=self._config(max_tokens))
        seg = round(time.perf_counter() - t0, 2)
        texto = r.texts[0] if hasattr(r, "texts") else str(r)
        pm = getattr(r, "perf_metrics", None)

        def _m(nombre):
            try:
                return round(float(getattr(pm, nombre)().mean), 1)
            except Exception:
                return None

        tokens = None
        try:
            tokens = int(pm.get_num_generated_tokens())
        except Exception:
            tokens = len(texto.split())
        return Respuesta(texto.strip(), seg, tokens, _m("get_ttft"), _m("get_tpot"), _m("get_throughput"))
