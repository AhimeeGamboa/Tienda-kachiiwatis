import os
from pathlib import Path

RUTA_PROYECTO = Path(__file__).resolve().parent

HOST_SERVIDOR = os.getenv("CHIIKAWA_HOST", "127.0.0.1")
HOST_ESCUCHA = os.getenv("CHIIKAWA_BIND", "0.0.0.0") 
PUERTO_TCP = int(os.getenv("CHIIKAWA_TCP", "5000"))
PUERTO_UDP = int(os.getenv("CHIIKAWA_UDP", "5001"))
PUERTO_HTTP = int(os.getenv("CHIIKAWA_HTTP", "8080"))

IPS_PERMITIDAS = {ip.strip() for ip in os.getenv("CHIIKAWA_PERMITIDAS", "").split(",") if ip.strip()}
PROB_PERDIDA_UDP = float(os.getenv("CHIIKAWA_PERDIDA", "0"))

ARCHIVO_VENTAS = RUTA_PROYECTO / "ventas.txt"
ARCHIVO_LOG = RUTA_PROYECTO / "registro_conexiones.log"

TIMEOUT_TCP = 5.0        
TIMEOUT_UDP = 1.0
REINTENTOS_UDP = 3
MAX_MENSAJE = 64 * 1024 

DESCUENTO_MINIMO = 1000.0
DESCUENTO_PORCENTAJE = 0.10
