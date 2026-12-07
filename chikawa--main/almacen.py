import csv
import threading
from pathlib import Path

from config import ARCHIVO_VENTAS, DESCUENTO_MINIMO, DESCUENTO_PORCENTAJE

CHIIKAWAS = [
    {"id": 1, "nombre": "Chiikawa", "precio": 287.92},
    {"id": 2, "nombre": "Hachiware", "precio": 287.92},
    {"id": 3, "nombre": "Usagi", "precio": 287.92},
    {"id": 4, "nombre": "Kuri Manju", "precio": 287.92},
    {"id": 5, "nombre": "Rakko", "precio": 287.92},
    {"id": 6, "nombre": "Momonga", "precio": 287.92},
]


class ErrorNegocio(Exception):
    """Petición válida a nivel de red pero que no se puede cumplir."""


def calcular_total(subtotal: float) -> dict:
    descuento = subtotal * DESCUENTO_PORCENTAJE if subtotal > DESCUENTO_MINIMO else 0.0
    return {"subtotal": round(subtotal, 2), "descuento": round(descuento, 2),
            "total": round(subtotal - descuento, 2)}


class Almacen:
    """Ventas en memoria + archivo CSV (nombre,precio), protegidas con un lock
    porque el servidor atiende varios clientes en hilos distintos."""

    def __init__(self, archivo: Path = ARCHIVO_VENTAS):
        self.archivo = Path(archivo)
        self._lock = threading.Lock()
        self._ventas = self._cargar()

    def _cargar(self):
        if not self.archivo.exists():
            return []
        ventas = []
        with open(self.archivo, newline="", encoding="utf-8") as f:
            for fila in csv.reader(f):
                if len(fila) == 2:
                    try:
                        ventas.append({"nombre": fila[0], "precio": float(fila[1])})
                    except ValueError:
                        continue          # línea dañada: se ignora
        return ventas

    def _guardar(self):
        with open(self.archivo, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([v["nombre"], v["precio"]] for v in self._ventas)

    def productos(self):
        return list(CHIIKAWAS)

    def registrar(self, nombre: str) -> dict:
        prod = next((c for c in CHIIKAWAS if c["nombre"] == nombre), None)
        if prod is None:
            raise ErrorNegocio(f"producto desconocido: {nombre!r}")
        with self._lock:
            self._ventas.append({"nombre": prod["nombre"], "precio": prod["precio"]})
            self._guardar()
            return {"indice": len(self._ventas) - 1, **self._ventas[-1]}

    def ventas(self):
        with self._lock:
            return [dict(v) for v in self._ventas]

    def eliminar(self, indice: int) -> dict:
        with self._lock:
            if not isinstance(indice, int) or not 0 <= indice < len(self._ventas):
                raise ErrorNegocio(f"índice fuera de rango: {indice!r}")
            borrada = self._ventas.pop(indice)
            self._guardar()
            return borrada

    def resumen(self):
        """Equivalente al groupby de pandas: cantidad, precio unitario y total por producto."""
        grupos = {}
        for v in self.ventas():
            g = grupos.setdefault(v["nombre"], {"nombre": v["nombre"], "cantidad": 0, "total": 0.0})
            g["cantidad"] += 1
            g["total"] = round(g["total"] + v["precio"], 2)
        for g in grupos.values():
            g["precio_unit"] = round(g["total"] / g["cantidad"], 2)
        return sorted(grupos.values(), key=lambda g: g["nombre"])

    def total(self) -> dict:
        return calcular_total(sum(v["precio"] for v in self.ventas()))
