import json
import struct

from config import MAX_MENSAJE

ENCABEZADO = struct.Struct("!I")


class ErrorProtocolo(Exception):
    """Mensaje mal formado o demasiado grande."""


def codificar(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def decodificar(datos: bytes):
    try:
        return json.loads(datos.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ErrorProtocolo(f"JSON inválido: {e}") from e


def _leer_exacto(sock, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        trozo = sock.recv(n - len(buf))
        if not trozo:
            raise ConnectionError("la conexión se cerró antes de completar el mensaje")
        buf.extend(trozo)
    return bytes(buf)


def enviar_tcp(sock, obj) -> None:
    cuerpo = codificar(obj)
    if len(cuerpo) > MAX_MENSAJE:
        raise ErrorProtocolo("mensaje demasiado grande")
    sock.sendall(ENCABEZADO.pack(len(cuerpo)) + cuerpo)


def recibir_tcp(sock):
    (largo,) = ENCABEZADO.unpack(_leer_exacto(sock, ENCABEZADO.size))
    if largo > MAX_MENSAJE:
        raise ErrorProtocolo(f"mensaje de {largo} bytes excede el máximo permitido")
    return decodificar(_leer_exacto(sock, largo))
