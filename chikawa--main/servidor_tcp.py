import logging
import socket
import socketserver
import threading

import config
from almacen import Almacen, ErrorNegocio
from protocolo import ErrorProtocolo, enviar_tcp, recibir_tcp, codificar

log = logging.getLogger("tcp")


def notificar_udp(evento: dict, destino=("127.0.0.1", config.PUERTO_UDP)) -> None:
    """Avisa al concentrador UDP (fire-and-forget). Si no está, la venta sigue valiendo."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(codificar({"tipo": "EVENTO", **evento}), destino)
    except OSError as e:
        log.warning("no se pudo notificar por UDP: %s", e)


class ManejadorTCP(socketserver.BaseRequestHandler):
    def handle(self):
        ip, puerto = self.client_address
        srv = self.server
        if srv.permitidas and ip not in srv.permitidas:
            log.warning("RECHAZADO %s:%s (IP no permitida)", ip, puerto)
            return
        self.request.settimeout(config.TIMEOUT_TCP * 6)   # un cliente mudo no bloquea un hilo para siempre
        log.info("CONEXION %s:%s", ip, puerto)
        try:
            while True:
                try:
                    peticion = recibir_tcp(self.request)
                except ConnectionError:
                    break                                   # el cliente cerró limpiamente
                except ErrorProtocolo as e:
                    self._responder({"ok": False, "error": str(e)})
                    break                                   # el flujo ya no es confiable: se cierra
                respuesta = self._atender(peticion, ip)
                self._responder(respuesta)
        except (socket.timeout, OSError) as e:
            log.info("conexión %s:%s terminada: %s", ip, puerto, e)
        finally:
            log.info("DESCONEXION %s:%s", ip, puerto)

    def _responder(self, obj):
        try:
            enviar_tcp(self.request, obj)
        except OSError:
            pass

    def _atender(self, p, ip):
        if not isinstance(p, dict) or "op" not in p:
            return {"ok": False, "error": "falta el campo 'op'"}
        op = str(p["op"]).upper()
        alm: Almacen = self.server.almacen
        log.info("%s op=%s", ip, op)
        try:
            if op == "PING":
                datos = "PONG"
            elif op == "PRODUCTOS":
                datos = alm.productos()
            elif op == "REGISTRAR":
                datos = alm.registrar(p.get("nombre"))
                self.server.notificar({"evento": "VENTA", "producto": datos["nombre"],
                                       "precio": datos["precio"], "cliente": ip})
            elif op == "VENTAS":
                datos = alm.ventas()
            elif op == "RESUMEN":
                datos = alm.resumen()
            elif op == "TOTAL":
                datos = alm.total()
            elif op == "ELIMINAR":
                datos = alm.eliminar(p.get("indice"))
                self.server.notificar({"evento": "ELIMINADA", "producto": datos["nombre"],
                                       "precio": datos["precio"], "cliente": ip})
            else:
                return {"ok": False, "error": f"operación desconocida: {op}"}
            return {"ok": True, "datos": datos}
        except ErrorNegocio as e:
            return {"ok": False, "error": str(e)}
        except Exception:                                   # un bug no debe tumbar al servidor
            log.exception("error interno en op=%s", op)
            return {"ok": False, "error": "error interno del servidor"}


class ServidorTCP(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, direccion, almacen=None, permitidas=None, notificar=notificar_udp):
        super().__init__(direccion, ManejadorTCP)
        self.almacen = almacen or Almacen()
        self.permitidas = set(config.IPS_PERMITIDAS if permitidas is None else permitidas)
        self.notificar = notificar


def configurar_log():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(name)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(config.ARCHIVO_LOG, encoding="utf-8")])


if __name__ == "__main__":
    configurar_log()
    with ServidorTCP((config.HOST_ESCUCHA, config.PUERTO_TCP)) as srv:
        log.info("Servidor TCP escuchando en %s:%s (hilos: %s)", *srv.server_address, threading.active_count())
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            log.info("servidor detenido")
