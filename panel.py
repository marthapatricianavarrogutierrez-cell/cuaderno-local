"""Panel de resultados (sólo lectura) en http://127.0.0.1:8765.

La dirección la fija la política BLOQUEADA (panel_host). Si alguien intenta 0.0.0.0, el agente no
arranca. Así la docente consulta el registro en el navegador sin exponerlo a la red.

    python panel.py
"""
from __future__ import annotations

import csv
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cuaderno_local import config, politica


class Panel(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.headers.get("Origin"):  # bloquea solicitudes de origen cruzado (otros sitios web)
            self.send_error(403, "Origen cruzado no permitido")
            return
        hoja = config.RAIZ / pol.get("carpeta_salida") / "registro.csv"
        filas = list(csv.reader(open(hoja, encoding="utf-8-sig"))) if hoja.exists() else [["Sin registros todavía"]]
        tabla = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in f) + "</tr>" for f in filas)
        cuerpo = (f"<html><meta charset='utf-8'><title>Cuaderno local</title><body style='font-family:sans-serif'>"
                  f"<h2>Cuaderno local · registro</h2><table border=1 cellpadding=6>{tabla}</table></body></html>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(cuerpo.encode("utf8"))

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    pol = politica.cargar()
    host, puerto = pol.get("panel_host"), int(pol.get("panel_puerto"))
    print(f"Panel en http://{host}:{puerto} (sólo esta máquina). Ctrl+C para cerrar.")
    ThreadingHTTPServer((host, puerto), Panel).serve_forever()
