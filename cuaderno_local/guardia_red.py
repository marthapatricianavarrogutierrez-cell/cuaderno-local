"""Guardia de salida: dentro de este proceso sólo se permiten conexiones a la propia máquina.

Intercepta socket.connect / connect_ex / create_connection y getaddrinfo. Cualquier intento de
conectarse a otro host se bloquea y queda en el log de auditoría. No sustituye a un firewall del
sistema (un proceso hijo o una biblioteca en C podrían saltárselo); por eso la prueba con el Wi-Fi
apagado se hace además de esta guardia.
"""
from __future__ import annotations

import ipaddress
import socket

_ORIG_CONNECT = socket.socket.connect
_ORIG_CONNECT_EX = socket.socket.connect_ex
_ORIG_GETADDRINFO = socket.getaddrinfo
_activa = False
_bloqueos: list[str] = []


class SalidaBloqueada(ConnectionRefusedError):
    pass


def _es_local(host) -> bool:
    if host is None:
        return True
    h = str(host).strip("[]").lower()
    if h in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(h.split("%")[0]).is_loopback
    except ValueError:
        return False


def _host_de(direccion):
    if isinstance(direccion, tuple) and direccion:
        return direccion[0]
    return direccion  # sockets AF_UNIX u otros: se tratan como locales si no son tuplas


def _registrar(host, auditor) -> None:
    _bloqueos.append(str(host))
    if auditor is not None:
        auditor.evento("red_bloqueada", destino=str(host))


def activar(auditor=None) -> None:
    """Instala la guardia. Idempotente."""
    global _activa
    if _activa:
        return

    def connect(self, direccion):
        host = _host_de(direccion)
        if isinstance(direccion, tuple) and not _es_local(host):
            _registrar(host, auditor)
            raise SalidaBloqueada(f"Salida bloqueada por la política: {host}")
        return _ORIG_CONNECT(self, direccion)

    def connect_ex(self, direccion):
        host = _host_de(direccion)
        if isinstance(direccion, tuple) and not _es_local(host):
            _registrar(host, auditor)
            return 111  # ECONNREFUSED
        return _ORIG_CONNECT_EX(self, direccion)

    def getaddrinfo(host, *a, **k):
        if not _es_local(host):
            _registrar(host, auditor)
            raise SalidaBloqueada(f"Resolución DNS bloqueada por la política: {host}")
        return _ORIG_GETADDRINFO(host, *a, **k)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.getaddrinfo = getaddrinfo
    _activa = True


def desactivar() -> None:
    global _activa
    socket.socket.connect = _ORIG_CONNECT
    socket.socket.connect_ex = _ORIG_CONNECT_EX
    socket.getaddrinfo = _ORIG_GETADDRINFO
    _activa = False


def bloqueos() -> list[str]:
    return list(_bloqueos)
