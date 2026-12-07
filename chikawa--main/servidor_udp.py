"""Concentrador UDP de eventos en vivo (puerto 5001).

¿Por qué UDP? Los avisos "se vendió un Usagi" son informativos y se repiten todo el
tiempo: si uno se pierde no pasa nada, y no vale la pena el costo de conexión,
retransmisión y bloqueo de TCP. Importa más la rapidez.

Como UDP no garantiza entrega ni orden, cada evento lleva un número de secuencia
("seq") y el cliente detecta pérdidas (huecos) y desorden (seq menor al último).

Mensajes (un JSON por datagrama):
    cliente -> hub   {"tipo":"SUSCRIBIR"}  /  {"tipo":"DESUSCRIBIR"}  /  {"tipo":"PING","t":123.4}
    servidor TCP->hub {"tipo":"EVENTO", ...}   (solo desde IPs de confianza)
    hub -> cliente   {"tipo":"OK"} / {"tipo":"PONG","t":123.4} / {"tipo":"EVENTO","seq":7,...}
"""
import logging
import random
import socket
import threading
import time

import config
from protocolo import ErrorProtocolo, codificar, decodificar

log = logging.getLogger("udp")
EXPIRA_SUSCRIPTOR = 60.0          # segundos sin renovar -> se da de baja
IPS_CONFIANZA_EVENTOS = {"127.0.0.1"}


class ConcentradorUDP:
    def __init__(self, direccion, prob_perdida=None, confianza=None):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(direccion)
        self.sock.settimeout(0.5)
        self.direccion = self.sock.getsockname()
        self.prob_perdida = config.PROB_PERDIDA_UDP if prob_perdida is None else prob_perdida
        self.confianza = set(IPS_CONFIANZA_EVENTOS if confianza is None else confianza)
        self.suscriptores = {}            # (ip, puerto) -> última vez visto
        self.seq = 0
        self._activo = threading.Event()
        self._hilo = None

    def _enviar(self, obj, destino, sujeto_a_perdida=False):
        if sujeto_a_perdida and random.random() < self.prob_perdida:
            log.info("(simulación) datagrama descartado hacia %s", destino)
            return
        self.sock.sendto(codificar(obj), destino)

    def _limpiar(self):
        ahora = time.monotonic()
        for dest in [d for d, t in self.suscriptores.items() if ahora - t > EXPIRA_SUSCRIPTOR]:
            del self.suscriptores[dest]
            log.info("suscriptor expirado %s", dest)

    def _procesar(self, datos, origen):
        try:
            msg = decodificar(datos)
            tipo = msg["tipo"]
        except (ErrorProtocolo, KeyError, TypeError):
            log.warning("datagrama inválido de %s", origen)
            return
        if tipo == "SUSCRIBIR":
            nuevo = origen not in self.suscriptores
            self.suscriptores[origen] = time.monotonic()
            if nuevo:
                log.info("suscriptor nuevo %s (total %d)", origen, len(self.suscriptores))
            self._enviar({"tipo": "OK"}, origen)
        elif tipo == "DESUSCRIBIR":
            self.suscriptores.pop(origen, None)
        elif tipo == "PING":
            self._enviar({"tipo": "PONG", "t": msg.get("t")}, origen)
        elif tipo == "EVENTO":
            if origen[0] not in self.confianza:
                log.warning("EVENTO rechazado: %s no es de confianza", origen[0])
                return
            self.seq += 1
            evento = {k: v for k, v in msg.items() if k != "tipo"}
            for dest in list(self.suscriptores):
                self._enviar({"tipo": "EVENTO", "seq": self.seq, **evento}, dest, sujeto_a_perdida=True)
        else:
            log.warning("tipo desconocido %r de %s", tipo, origen)

    def serve_forever(self):
        self._activo.set()
        while self._activo.is_set():
            try:
                datos, origen = self.sock.recvfrom(config.MAX_MENSAJE)
            except socket.timeout:
                self._limpiar()
                continue
            except OSError:
                break
            self._procesar(datos, origen)

    def iniciar_hilo(self):
        self._hilo = threading.Thread(target=self.serve_forever, daemon=True)
        self._hilo.start()
        return self

    def cerrar(self):
        self._activo.clear()
        if self._hilo:
            self._hilo.join(timeout=2)
        self.sock.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    hub = ConcentradorUDP((config.HOST_ESCUCHA, config.PUERTO_UDP))
    log.info("Concentrador UDP en %s:%s (pérdida simulada %.0f%%)", *hub.direccion, hub.prob_perdida * 100)
    try:
        hub.serve_forever()
    except KeyboardInterrupt:
        log.info("detenido")
