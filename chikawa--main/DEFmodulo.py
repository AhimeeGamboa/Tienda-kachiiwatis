import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from cliente_udp import EscuchaUDP, ping_udp
from cliente_tcp import ClienteTCP, ErrorRed, ErrorServidor

try:
    from playsound3 import playsound
except ImportError:          # el sonido es opcional: la tienda funciona sin él
    playsound = None

RUTA_PROYECTO = Path(__file__).resolve().parent
RUTA_AUDIO = RUTA_PROYECTO / "audio"

cliente = ClienteTCP()

AUDIOS = {
    "Usagi": "usagi.mp3", "Hachiware": "hachiware.mp3", "Chiikawa": "chiikawa.mp3",
    "Momonga": "momonga.mp3", "Kuri Manju": "Kurimanju.mp3", "Rakko": "rakko.mp3",
}


def _error_red(e):
    messagebox.showerror("Error de red", f"{e}\n\n¿Está corriendo servidor_tcp.py?")


def _sonar(nombre):
    archivo = AUDIOS.get(nombre)
    if playsound and archivo:
        # en un hilo para que el sonido no congele la ventana
        threading.Thread(target=lambda: playsound(str(RUTA_AUDIO / archivo)), daemon=True).start()


def ventana_registrar():
    try:
        productos = cliente.productos()
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)

    win = tk.Toplevel()
    win.title("Registrar Venta")
    win.geometry("350x250")
    win.configure(bg="khaki")
    tk.Label(win, text="Selecciona un producto:", font=("Arial", 12), bg="khaki").pack(pady=10)

    opciones = [c["nombre"] for c in productos]
    seleccion = tk.StringVar(value=opciones[0])
    ttk.OptionMenu(win, seleccion, opciones[0], *opciones).pack(pady=5)

    def registrar():
        nombre = seleccion.get()
        try:
            cliente.registrar(nombre)
        except (ErrorRed, ErrorServidor) as e:
            return _error_red(e)
        messagebox.showinfo("Venta Registrada", f"✔ Venta: {nombre}")
        win.destroy()
        _sonar(nombre)

    ttk.Button(win, text="Registrar", command=registrar).pack(pady=20)


def ventana_mostrar():
    try:
        resumen = cliente.resumen()
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)
    if not resumen:
        messagebox.showwarning("Sin ventas", "No hay ventas registradas.")
        return

    tabla = pd.DataFrame(resumen).set_index("nombre")[["cantidad", "precio_unit", "total"]]
    win = tk.Toplevel()
    win.title("Lista de Ventas")
    win.geometry("400x350")
    win.configure(bg="peach puff")
    txt = tk.Text(win, width=50, height=15)
    txt.pack(pady=10)
    txt.insert(tk.END, "✦ Lista de Ventas Agrupadas ✦\n\n")
    txt.insert(tk.END, tabla.to_string())
    txt.config(state="disabled")


def ventana_total():
    try:
        t = cliente.total()
        hay_ventas = bool(cliente.ventas())
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)
    if not hay_ventas:
        messagebox.showwarning("Sin ventas", "No hay ventas registradas.")
        return
    messagebox.showinfo("Total de Ventas",
                        f"Subtotal: ${t['subtotal']:.2f}\n"
                        f"Descuento: ${t['descuento']:.2f}\n"
                        f"Total: ${t['total']:.2f}")


def ventana_grafica():
    try:
        resumen = cliente.resumen()
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)
    if not resumen:
        messagebox.showwarning("Sin ventas", "No hay ventas para graficar.")
        return

    win = tk.Toplevel()
    win.title("Gráfica de Ventas")
    win.geometry("600x400")
    figura = plt.Figure(figsize=(6, 4))
    ax = figura.add_subplot(111)
    ax.pie([r["total"] for r in resumen], labels=[r["nombre"] for r in resumen],
           autopct='%1.1f%%', startangle=90,
           colors=['mistyrose', 'steelblue', 'palegreen', 'mediumpurple', 'khaki', 'cornsilk'])
    ax.set_title("Ventas por Producto")
    canvas = FigureCanvasTkAgg(figura, master=win)
    canvas.draw()
    canvas.get_tk_widget().pack()


def ventana_eliminar():
    try:
        ventas = cliente.ventas()
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)
    if not ventas:
        messagebox.showwarning("Sin ventas", "No hay ventas registradas.")
        return

    win = tk.Toplevel()
    win.title("Eliminar Venta")
    win.geometry("400x300")
    win.configure(bg="cornflower blue")
    tk.Label(win, text="Selecciona una venta a eliminar:", font=("Arial", 12), bg="cornflower blue").pack(pady=10)
    lista = tk.Listbox(win, width=50, height=10)
    lista.pack()
    for i, v in enumerate(ventas):
        lista.insert(tk.END, f"{i+1}. {v['nombre']} — ${v['precio']}")

    def eliminar():
        seleccion = lista.curselection()
        if not seleccion:
            return messagebox.showerror("Error", "Debes seleccionar una venta.")
        try:
            cliente.eliminar(seleccion[0])
        except (ErrorRed, ErrorServidor) as e:
            return _error_red(e)
        messagebox.showinfo("Eliminado", "Venta eliminada correctamente.")
        win.destroy()

    ttk.Button(win, text="Eliminar", command=eliminar).pack(pady=15)



def ventana_eventos_udp():
    """Cliente UDP: muestra las ventas en vivo y cuenta paquetes perdidos/desordenados."""
    win = tk.Toplevel()
    win.title("Ventas en vivo (UDP)")
    win.geometry("480x380")
    win.configure(bg="lavender")

    tk.Label(win, text="Ventas en vivo", font=("Arial", 12, "bold"), bg="lavender").pack(pady=(10, 2))
    lbl_lat = tk.Label(win, text="Latencia UDP: ...", bg="lavender")
    lbl_lat.pack()
    lbl_stats = tk.Label(win, text="Recibidos: 0   Perdidos: 0   Desordenados: 0", bg="lavender")
    lbl_stats.pack(pady=4)
    lista = tk.Listbox(win, width=60, height=12)
    lista.pack(padx=10, pady=6)

    cola = queue.Queue()      # los hilos de red no tocan la interfaz: dejan mensajes en la cola
    escucha = EscuchaUDP(al_evento=lambda e: cola.put(("evento", e)),
                         al_estado=lambda s: cola.put(("stats", s))).iniciar()

    def medir():
        ms = ping_udp()
        cola.put(("lat", ms))
    threading.Thread(target=medir, daemon=True).start()

    def vaciar():
        try:
            while True:
                tipo, dato = cola.get_nowait()
                if tipo == "evento":
                    lista.insert(0, f"#{dato['seq']}  {dato.get('evento')}: {dato.get('producto')}  ${dato.get('precio')}")
                elif tipo == "stats":
                    lbl_stats.config(text="Recibidos: {recibidos}   Perdidos: {perdidos}   Desordenados: {desordenados}".format(**dato))
                elif tipo == "lat":
                    lbl_lat.config(text=f"Latencia UDP: {dato:.1f} ms" if dato is not None
                                   else "Latencia UDP: sin respuesta (¿corre servidor_udp.py?)")
        except queue.Empty:
            pass
        if win.winfo_exists():
            win.after(200, vaciar)

    def cerrar():
        escucha.detener()
        win.destroy()

    win.protocol("WM_DELETE_WINDOW", cerrar)
    vaciar()
