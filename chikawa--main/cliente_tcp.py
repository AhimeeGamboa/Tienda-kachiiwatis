import socket

import config
from protocolo import ErrorProtocolo, enviar_tcp, recibir_tcp


class ErrorRed(Exception):
    """No se pudo hablar con el servidor (caído, timeout, firewall, etc.)."""


class ErrorServidor(Exception):
    """El servidor respondió, pero rechazó la petición."""


class ClienteTCP:
    def __init__(self, host=None, puerto=None, timeout=None):
        self.host = host or config.HOST_SERVIDOR
        self.puerto = puerto or config.PUERTO_TCP
        self.timeout = timeout or config.TIMEOUT_TCP

    def solicitar(self, op, **campos):
        """Una conexión por petición (simple y sin estado). Devuelve 'datos' o lanza excepción."""
        try:
            with socket.create_connection((self.host, self.puerto), timeout=self.timeout) as s:
                s.settimeout(self.timeout)
                enviar_tcp(s, {"op": op, **campos})
                resp = recibir_tcp(s)
        except socket.timeout as e:
            raise ErrorRed(f"tiempo agotado hablando con {self.host}:{self.puerto}") from e
        except (OSError, ConnectionError, ErrorProtocolo) as e:
            raise ErrorRed(f"no se pudo conectar con {self.host}:{self.puerto} ({e})") from e
        if not resp.get("ok"):
            raise ErrorServidor(resp.get("error", "error desconocido"))
        return resp["datos"]

    def ping(self):             return self.solicitar("PING")
    def productos(self):        return self.solicitar("PRODUCTOS")
    def registrar(self, nombre): return self.solicitar("REGISTRAR", nombre=nombre)
    def ventas(self):           return self.solicitar("VENTAS")
    def resumen(self):          return self.solicitar("RESUMEN")
    def total(self):            return self.solicitar("TOTAL")
    def eliminar(self, indice): return self.solicitar("ELIMINAR", indice=indice)


if __name__ == "__main__":
    c = ClienteTCP()
    menu = "1) Registrar  2) Ventas  3) Total  4) Eliminar  5) Salir > "
    try:
        while (op := input(menu).strip()) != "5":
            try:
                if op == "1":
                    for p in c.productos():
                        print(f"  {p['id']}. {p['nombre']}  ${p['precio']}")
                    nombre = {str(p["id"]): p["nombre"] for p in c.productos()}.get(input("id> ").strip(), "")
                    print(c.registrar(nombre))
                elif op == "2":
                    for i, v in enumerate(c.ventas(), 1):
                        print(f"  {i}. {v['nombre']} ${v['precio']}")
                elif op == "3":
                    print(c.total())
                elif op == "4":
                    print(c.eliminar(int(input("número de venta> ")) - 1))
            except (ErrorRed, ErrorServidor, ValueError) as e:
                print("ERROR:", e)
    except (EOFError, KeyboardInterrupt):
        pass
