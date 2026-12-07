"""Cliente UDP: se suscribe a los eventos en vivo y mide pérdida, desorden y latencia."""
import socket
import threading
import time

import config
from protocolo import ErrorProtocolo, codificar, decodificar


class EscuchaUDP:
    """Hilo que recibe eventos y lleva estadísticas.

    Detección con el número de secuencia (seq) que pone el servidor:
      seq == esperado  -> normal
      seq >  esperado  -> se perdieron (seq - esperado) datagramas
      seq <  esperado  -> llegó tarde/desordenado (o duplicado); se avisa pero no se pierde
    """

    def __init__(self, host=None, puerto=None, al_evento=None, al_estado=None):
        self.destino = (host or config.HOST_SERVIDOR, puerto or config.PUERTO_UDP)
        self.al_evento = al_evento or (lambda e: None)
        self.al_estado = al_estado or (lambda s: None)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.5)
        self.recibidos = self.perdidos = self.desordenados = 0
        self.ultimo = 0                       # mayor seq visto
        self._vistos = set()
        self._activo = threading.Event()
        self._hilo = None

    def _suscribir(self):
        self.sock.sendto(codificar({"tipo": "SUSCRIBIR"}), self.destino)

    def procesar(self, msg):
        """Actualiza estadísticas con un mensaje ya decodificado (separado para poder probarlo)."""
        if msg.get("tipo") != "EVENTO" or not isinstance(msg.get("seq"), int):
            return
        seq = msg["seq"]
        if seq in self._vistos:
            return                            # duplicado
        self._vistos.add(seq)
        if self.ultimo == 0:
            self.ultimo = seq                 # primer evento: no sabemos qué hubo antes
        elif seq > self.ultimo:
            self.perdidos += seq - self.ultimo - 1
            self.ultimo = seq
        else:
            self.desordenados += 1
            self.perdidos = max(0, self.perdidos - 1)   # el "perdido" en realidad solo llegó tarde
        self.recibidos += 1
        self.al_evento(msg)
        self.al_estado(self.estadisticas())

    def estadisticas(self):
        return {"recibidos": self.recibidos, "perdidos": self.perdidos, "desordenados": self.desordenados}

    def _bucle(self):
        renovar = 0.0
        while self._activo.is_set():
            if time.monotonic() >= renovar:   # la suscripción expira, se renueva cada 20 s
                try:
                    self._suscribir()
                except OSError:
                    pass
                renovar = time.monotonic() + 20
            try:
                datos, _ = self.sock.recvfrom(config.MAX_MENSAJE)
                self.procesar(decodificar(datos))
            except socket.timeout:
                continue
            except ErrorProtocolo:
                continue
            except OSError:
                break

    def iniciar(self):
        self._activo.set()
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()
        return self

    def detener(self):
        self._activo.clear()
        try:
            self.sock.sendto(codificar({"tipo": "DESUSCRIBIR"}), self.destino)
        except OSError:
            pass
        if self._hilo:
            self._hilo.join(timeout=2)
        self.sock.close()


def ping_udp(host=None, puerto=None, intentos=None, timeout=None):
    """Latencia (ms) a un servidor UDP. Reintenta porque el datagrama o su respuesta pueden perderse.
    Devuelve None si nadie responde."""
    destino = (host or config.HOST_SERVIDOR, puerto or config.PUERTO_UDP)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout or config.TIMEOUT_UDP)
        for _ in range(intentos or config.REINTENTOS_UDP):
            t0 = time.perf_counter()
            s.sendto(codificar({"tipo": "PING", "t": t0}), destino)
            try:
                while True:                   # ignora datagramas viejos que no sean nuestro PONG
                    datos, _ = s.recvfrom(config.MAX_MENSAJE)
                    try:
                        msg = decodificar(datos)
                    except ErrorProtocolo:
                        continue
                    if msg.get("tipo") == "PONG" and msg.get("t") == t0:
                        return (time.perf_counter() - t0) * 1000
            except socket.timeout:
                continue
            except OSError:
                return None
    return None


if __name__ == "__main__":
    def mostrar(e):
        print(f"[seq {e['seq']}] {e.get('evento')}: {e.get('producto')} ${e.get('precio')} (cliente {e.get('cliente')})")
    esc = EscuchaUDP(al_evento=mostrar, al_estado=lambda s: print("   ", s)).iniciar()
    print("Escuchando eventos UDP... Ctrl+C para salir. Latencia:", ping_udp())
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        esc.detener()
